import "server-only";
import {
  createCipheriv,
  createDecipheriv,
  createHmac,
  randomBytes,
  randomUUID,
} from "node:crypto";
import { authDatabase, signingKey } from "./auth-store";
import { previewEnabled } from "./preview";
import { AuthError } from "./auth-server";
import type {
  CommunityCommand,
  CommunityQuery,
  CommunitySnapshot,
  Position,
} from "@/types/community";

type Row = Record<string, string | number | null>;
function database() {
  const db = authDatabase();
  db.exec(`
    CREATE TABLE IF NOT EXISTS community_profiles(user_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, code TEXT UNIQUE NOT NULL);
    CREATE TABLE IF NOT EXISTS community_memberships(user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, circle INTEGER NOT NULL, PRIMARY KEY(user_id,circle));
    CREATE TABLE IF NOT EXISTS community_posts(id TEXT PRIMARY KEY, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, circle INTEGER NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, created_at INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS community_post_time ON community_posts(circle,created_at);
    CREATE TABLE IF NOT EXISTS community_replies(id TEXT PRIMARY KEY, post_id TEXT REFERENCES community_posts(id) ON DELETE CASCADE, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, body TEXT NOT NULL, created_at INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS community_reply_post ON community_replies(post_id,created_at);
    CREATE TABLE IF NOT EXISTS community_likes(post_id TEXT REFERENCES community_posts(id) ON DELETE CASCADE, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, PRIMARY KEY(post_id,user_id));
    CREATE TABLE IF NOT EXISTS community_blocks(owner TEXT REFERENCES accounts(id) ON DELETE CASCADE, member TEXT REFERENCES accounts(id) ON DELETE CASCADE, PRIMARY KEY(owner,member));
    CREATE TABLE IF NOT EXISTS community_threads(id TEXT PRIMARY KEY, sender TEXT REFERENCES accounts(id) ON DELETE CASCADE, recipient TEXT REFERENCES accounts(id) ON DELETE CASCADE, pair TEXT UNIQUE NOT NULL, status TEXT NOT NULL, updated_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS community_messages(id TEXT PRIMARY KEY, thread_id TEXT REFERENCES community_threads(id) ON DELETE CASCADE, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, payload TEXT NOT NULL, created_at INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS community_message_time ON community_messages(thread_id,created_at);
    CREATE TABLE IF NOT EXISTS community_connections(id TEXT PRIMARY KEY, sender TEXT REFERENCES accounts(id) ON DELETE CASCADE, recipient TEXT REFERENCES accounts(id) ON DELETE CASCADE, pair TEXT UNIQUE NOT NULL, status TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS community_grants(connection_id TEXT REFERENCES community_connections(id) ON DELETE CASCADE, owner TEXT REFERENCES accounts(id) ON DELETE CASCADE, until_at INTEGER NOT NULL, PRIMARY KEY(connection_id,owner));
    CREATE TABLE IF NOT EXISTS community_positions(user_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, payload TEXT NOT NULL, expires_at INTEGER NOT NULL, captured_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS community_reports(id TEXT PRIMARY KEY, owner TEXT REFERENCES accounts(id) ON DELETE CASCADE, member TEXT REFERENCES accounts(id) ON DELETE CASCADE, payload TEXT NOT NULL, created_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS community_receipts(user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, request_id TEXT NOT NULL, created_at INTEGER NOT NULL, PRIMARY KEY(user_id,request_id));
  `);
  return db;
}
// Server-side encryption at rest, not end-to-end encryption. The server can decrypt.
function seal(scope: string, value: unknown) {
  const key = createHmac("sha256", signingKey())
    .update(`adey-community-v1:${scope}`)
    .digest();
  const iv = randomBytes(12),
    cipher = createCipheriv("aes-256-gcm", key, iv);
  cipher.setAAD(Buffer.from(scope));
  const data = Buffer.concat([
    cipher.update(JSON.stringify(value), "utf8"),
    cipher.final(),
  ]);
  return Buffer.concat([iv, cipher.getAuthTag(), data]).toString("base64");
}
function unseal<T>(scope: string, payload: string): T {
  const key = createHmac("sha256", signingKey())
    .update(`adey-community-v1:${scope}`)
    .digest();
  const data = Buffer.from(payload, "base64"),
    decipher = createDecipheriv("aes-256-gcm", key, data.subarray(0, 12));
  decipher.setAAD(Buffer.from(scope));
  decipher.setAuthTag(data.subarray(12, 28));
  return JSON.parse(
    Buffer.concat([
      decipher.update(data.subarray(28)),
      decipher.final(),
    ]).toString("utf8"),
  );
}
function blocked(user: string, other: string) {
  return !!database()
    .prepare(
      "SELECT 1 FROM community_blocks WHERE (owner=? AND member=?) OR (owner=? AND member=?)",
    )
    .get(user, other, other, user);
}
function member(user: string) {
  const row = database()
    .prepare(
      "SELECT id,display_name FROM accounts WHERE id=? AND (?=1 OR email IS NULL OR email NOT LIKE '%@preview.invalid')",
    )
    .get(user, previewEnabled() ? 1 : 0) as Row | undefined;
  if (!row) throw new AuthError("member_unavailable", 404);
  return {
    id: user,
    name: String(row.display_name || `Member ${user.slice(0, 6)}`),
  };
}
function cleanup() {
  const db = database(),
    now = Date.now();
  db.prepare("DELETE FROM community_grants WHERE until_at<=?").run(now);
  db.prepare(
    "DELETE FROM community_positions WHERE expires_at<=? OR NOT EXISTS(SELECT 1 FROM community_grants g WHERE g.owner=community_positions.user_id)",
  ).run(now);
  db.prepare("DELETE FROM community_receipts WHERE created_at<?").run(
    now - 86400000,
  );
}
function ownRow(
  table: "community_threads" | "community_connections",
  user: string,
  id: string,
) {
  const row = database()
    .prepare(`SELECT * FROM ${table} WHERE id=? AND (sender=? OR recipient=?)`)
    .get(id, user, user) as Row | undefined;
  if (
    !row ||
    blocked(user, String(row.sender === user ? row.recipient : row.sender))
  )
    throw new AuthError("member_unavailable", 404);
  return row;
}
function pair(a: string, b: string) {
  return [a, b].sort().join(":");
}
function requireOther(user: string, other: string) {
  if (user === other || blocked(user, other))
    throw new AuthError("member_unavailable", 404);
  member(other);
}
function requirePost(user: string, id: string) {
  const db = database(),
    row = db.prepare("SELECT * FROM community_posts WHERE id=?").get(id) as
      | Row
      | undefined;
  if (!row || blocked(user, String(row.user_id)))
    throw new AuthError("post_unavailable", 404);
  if (
    !db
      .prepare(
        "SELECT 1 FROM community_memberships WHERE user_id=? AND circle=?",
      )
      .get(user, row.circle)
  )
    throw new AuthError("join_circle_first", 403);
  return row;
}

export function communitySnapshot(
  user: string,
  query: CommunityQuery = {},
): CommunitySnapshot {
  const db = database();
  cleanup();
  const me = member(user);
  db.prepare(
    "INSERT OR IGNORE INTO community_profiles(user_id,code) VALUES(?,?)",
  ).run(user, randomBytes(8).toString("hex"));
  const code = (
    db
      .prepare("SELECT code FROM community_profiles WHERE user_id=?")
      .get(user) as Row
  ).code as string;
  const hidden = (other: string) => blocked(user, other);
  const rawPosts =
    query.circle === undefined
      ? []
      : (db
          .prepare(
            `SELECT p.* FROM community_posts p WHERE circle=? AND created_at<?
    AND NOT EXISTS(SELECT 1 FROM community_blocks b WHERE (b.owner=? AND b.member=p.user_id) OR (b.member=? AND b.owner=p.user_id))
    ORDER BY created_at DESC LIMIT 31`,
          )
          .all(
            query.circle,
            query.beforePost ?? Number.MAX_SAFE_INTEGER,
            user,
            user,
          ) as Row[]);
  const posts = rawPosts.slice(0, 30).map((p) => {
    const replies = (
      db
        .prepare(
          "SELECT * FROM community_replies WHERE post_id=? ORDER BY created_at DESC LIMIT 100",
        )
        .all(p.id) as Row[]
    )
      .filter((r) => !hidden(String(r.user_id)))
      .reverse();
    return {
      id: String(p.id),
      circle: Number(p.circle),
      author: member(String(p.user_id)),
      title: String(p.title),
      body: String(p.body),
      createdAt: Number(p.created_at),
      liked: !!db
        .prepare("SELECT 1 FROM community_likes WHERE post_id=? AND user_id=?")
        .get(p.id, user),
      likes: Number(
        (
          db
            .prepare(
              "SELECT COUNT(*) AS n FROM community_likes WHERE post_id=?",
            )
            .get(p.id) as Row
        ).n,
      ),
      replyCount: Number(
        (
          db
            .prepare(
              "SELECT COUNT(*) AS n FROM community_replies WHERE post_id=?",
            )
            .get(p.id) as Row
        ).n,
      ),
      replies: replies.map((r) => ({
        id: String(r.id),
        author: member(String(r.user_id)),
        body: String(r.body),
        createdAt: Number(r.created_at),
      })),
    };
  });
  const threads = (
    db
      .prepare(
        "SELECT * FROM community_threads WHERE sender=? OR recipient=? ORDER BY updated_at DESC LIMIT 100",
      )
      .all(user, user) as Row[]
  )
    .filter((r) => !hidden(String(r.sender === user ? r.recipient : r.sender)))
    .map((r) => ({
      id: String(r.id),
      member: member(String(r.sender === user ? r.recipient : r.sender)),
      incoming: r.recipient === user,
      status: r.status as "pending" | "accepted" | "declined",
      updatedAt: Number(r.updated_at),
    }));
  const connections = (
    db
      .prepare(
        "SELECT * FROM community_connections WHERE sender=? OR recipient=?",
      )
      .all(user, user) as Row[]
  )
    .filter((r) => !hidden(String(r.sender === user ? r.recipient : r.sender)))
    .map((r) => {
      const other = String(r.sender === user ? r.recipient : r.sender);
      const grant = (owner: string) =>
        Number(
          (
            db
              .prepare(
                "SELECT until_at FROM community_grants WHERE connection_id=? AND owner=?",
              )
              .get(r.id, owner) as Row | undefined
          )?.until_at || 0,
        );
      const receivingUntil = r.status === "accepted" ? grant(other) : 0;
      const position = receivingUntil
        ? (db
            .prepare(
              "SELECT payload FROM community_positions WHERE user_id=? AND expires_at>?",
            )
            .get(other, Date.now()) as Row | undefined)
        : undefined;
      return {
        id: String(r.id),
        member: member(other),
        incoming: r.recipient === user,
        status: r.status as "pending" | "accepted",
        sharingUntil: grant(user),
        receivingUntil,
        position: position
          ? unseal<Position>(other, String(position.payload))
          : null,
      };
    });
  let rawMessages: Row[] = [];
  if (query.thread) {
    const thread = ownRow("community_threads", user, query.thread);
    if (thread.status === "accepted")
      rawMessages = db
        .prepare(
          "SELECT * FROM community_messages WHERE thread_id=? AND created_at<? ORDER BY created_at DESC LIMIT 51",
        )
        .all(
          query.thread,
          query.beforeMessage ?? Number.MAX_SAFE_INTEGER,
        ) as Row[];
  }
  return {
    me: { ...me, code },
    joined: (
      db
        .prepare("SELECT circle FROM community_memberships WHERE user_id=?")
        .all(user) as Row[]
    ).map((r) => Number(r.circle)),
    posts,
    nextPost: rawPosts.length > 30 ? Number(rawPosts[29].created_at) : null,
    threads,
    connections,
    messages: rawMessages
      .slice(0, 50)
      .reverse()
      .map((r) => ({
        id: String(r.id),
        authorId: String(r.user_id),
        body: unseal<string>(String(r.thread_id), String(r.payload)),
        createdAt: Number(r.created_at),
      })),
    nextMessage:
      rawMessages.length > 50 ? Number(rawMessages[49].created_at) : null,
  };
}

export function communityMutate(
  user: string,
  command: CommunityCommand,
  requestId: string,
) {
  const db = database();
  member(user);
  cleanup();
  db.exec("BEGIN IMMEDIATE");
  try {
    if (
      db
        .prepare(
          "SELECT 1 FROM community_receipts WHERE user_id=? AND request_id=?",
        )
        .get(user, requestId)
    ) {
      db.exec("COMMIT");
      return;
    }
    const now = Date.now();
    switch (command.type) {
      case "join":
        if (command.joined)
          db.prepare(
            "INSERT OR IGNORE INTO community_memberships VALUES(?,?)",
          ).run(user, command.circle);
        else
          db.prepare(
            "DELETE FROM community_memberships WHERE user_id=? AND circle=?",
          ).run(user, command.circle);
        break;
      case "post": {
        if (
          !db
            .prepare(
              "SELECT 1 FROM community_memberships WHERE user_id=? AND circle=?",
            )
            .get(user, command.circle)
        )
          throw new AuthError("join_circle_first", 403);
        // Monotonic timestamps make cursor pagination stable, including rapid writes.
        const at = Math.max(
          now,
          Number(
            (
              db
                .prepare("SELECT MAX(created_at) AS n FROM community_posts")
                .get() as Row
            ).n || 0,
          ) + 1,
        );
        db.prepare("INSERT INTO community_posts VALUES(?,?,?,?,?,?)").run(
          randomUUID(),
          user,
          command.circle,
          command.title,
          command.body,
          at,
        );
        break;
      }
      case "reply":
        requirePost(user, command.postId);
        db.prepare("INSERT INTO community_replies VALUES(?,?,?,?,?)").run(
          randomUUID(),
          command.postId,
          user,
          command.body,
          now,
        );
        break;
      case "like":
        requirePost(user, command.postId);
        if (command.liked)
          db.prepare("INSERT OR IGNORE INTO community_likes VALUES(?,?)").run(
            command.postId,
            user,
          );
        else
          db.prepare(
            "DELETE FROM community_likes WHERE post_id=? AND user_id=?",
          ).run(command.postId, user);
        break;
      case "deletePost":
        if (
          !db
            .prepare("DELETE FROM community_posts WHERE id=? AND user_id=?")
            .run(command.postId, user).changes
        )
          throw new AuthError("post_unavailable", 404);
        break;
      case "deleteReply":
        if (
          !db
            .prepare("DELETE FROM community_replies WHERE id=? AND user_id=?")
            .run(command.replyId, user).changes
        )
          throw new AuthError("post_unavailable", 404);
        break;
      case "deleteMessage":
        if (
          !db
            .prepare("DELETE FROM community_messages WHERE id=? AND user_id=?")
            .run(command.messageId, user).changes
        )
          throw new AuthError("member_unavailable", 404);
        break;
      case "requestChat": {
        requireOther(user, command.memberId);
        const existing = db
          .prepare("SELECT status FROM community_threads WHERE pair=?")
          .get(pair(user, command.memberId)) as Row | undefined;
        if (existing?.status === "declined")
          throw new AuthError("member_unavailable", 404);
        db.prepare(
          "INSERT OR IGNORE INTO community_threads VALUES(?,?,?,?,?,?)",
        ).run(
          randomUUID(),
          user,
          command.memberId,
          pair(user, command.memberId),
          "pending",
          now,
        );
        break;
      }
      case "chatDecision": {
        const row = ownRow("community_threads", user, command.threadId);
        if (row.recipient !== user || row.status !== "pending")
          throw new AuthError("request_unavailable", 409);
        db.prepare(
          "UPDATE community_threads SET status=?,updated_at=? WHERE id=?",
        ).run(command.accept ? "accepted" : "declined", now, command.threadId);
        break;
      }
      case "message": {
        const row = ownRow("community_threads", user, command.threadId);
        if (row.status !== "accepted")
          throw new AuthError("request_not_accepted", 403);
        const at = Math.max(
          now,
          Number(
            (
              db
                .prepare(
                  "SELECT MAX(created_at) AS n FROM community_messages WHERE thread_id=?",
                )
                .get(command.threadId) as Row
            ).n || 0,
          ) + 1,
        );
        db.prepare("INSERT INTO community_messages VALUES(?,?,?,?,?)").run(
          randomUUID(),
          command.threadId,
          user,
          seal(command.threadId, command.body),
          at,
        );
        db.prepare("UPDATE community_threads SET updated_at=? WHERE id=?").run(
          at,
          command.threadId,
        );
        break;
      }
      case "block":
        requireOther(user, command.memberId);
        db.prepare("INSERT OR IGNORE INTO community_blocks VALUES(?,?)").run(
          user,
          command.memberId,
        );
        db.prepare("DELETE FROM community_connections WHERE pair=?").run(
          pair(user, command.memberId),
        );
        break;
      case "report":
        requireOther(user, command.memberId);
        db.prepare("INSERT INTO community_reports VALUES(?,?,?,?,?)").run(
          randomUUID(),
          user,
          command.memberId,
          seal(user, command.reason),
          now,
        );
        break;
      case "invite": {
        const row = db
          .prepare("SELECT user_id FROM community_profiles WHERE code=?")
          .get(command.code.toLowerCase()) as Row | undefined;
        if (!row) throw new AuthError("member_unavailable", 404);
        const other = String(row.user_id);
        requireOther(user, other);
        if (
          Number(
            (
              db
                .prepare(
                  "SELECT COUNT(*) AS n FROM community_connections WHERE sender=? OR recipient=?",
                )
                .get(user, user) as Row
            ).n,
          ) >= 25
        )
          throw new AuthError("connection_limit", 409);
        db.prepare(
          "INSERT OR IGNORE INTO community_connections VALUES(?,?,?,?,?)",
        ).run(randomUUID(), user, other, pair(user, other), "pending");
        break;
      }
      case "invitationDecision": {
        const row = ownRow("community_connections", user, command.connectionId);
        if (row.recipient !== user || row.status !== "pending")
          throw new AuthError("request_unavailable", 409);
        if (command.accept)
          db.prepare(
            "UPDATE community_connections SET status='accepted' WHERE id=?",
          ).run(command.connectionId);
        else
          db.prepare("DELETE FROM community_connections WHERE id=?").run(
            command.connectionId,
          );
        break;
      }
      case "removeConnection":
        ownRow("community_connections", user, command.connectionId);
        db.prepare("DELETE FROM community_connections WHERE id=?").run(
          command.connectionId,
        );
        break;
      case "startSharing": {
        const row = ownRow("community_connections", user, command.connectionId);
        if (row.status !== "accepted")
          throw new AuthError("request_not_accepted", 403);
        db.prepare(
          "INSERT INTO community_grants VALUES(?,?,?) ON CONFLICT(connection_id,owner) DO UPDATE SET until_at=excluded.until_at",
        ).run(command.connectionId, user, now + 15 * 60000);
        break;
      }
      case "stopSharing":
        db.prepare("DELETE FROM community_grants WHERE owner=?").run(user);
        db.prepare("DELETE FROM community_positions WHERE user_id=?").run(user);
        break;
      case "position": {
        if (
          !db
            .prepare(
              "SELECT 1 FROM community_grants WHERE owner=? AND until_at>?",
            )
            .get(user, now)
        )
          throw new AuthError("sharing_not_active", 403);
        if (
          command.capturedAt < now - 60000 ||
          command.capturedAt > now + 10000
        )
          throw new AuthError("location_expired", 400);
        const { lat, lng, accuracy, capturedAt } = command;
        db.prepare(
          `INSERT INTO community_positions VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,expires_at=excluded.expires_at,captured_at=excluded.captured_at WHERE excluded.captured_at>=community_positions.captured_at`,
        ).run(
          user,
          seal(user, { lat, lng, accuracy, capturedAt }),
          Math.min(now, capturedAt) + 60000,
          capturedAt,
        );
        break;
      }
    }
    db.prepare("INSERT INTO community_receipts VALUES(?,?,?)").run(
      user,
      requestId,
      now,
    );
    db.exec("COMMIT");
  } catch (error) {
    db.exec("ROLLBACK");
    throw error;
  }
}
