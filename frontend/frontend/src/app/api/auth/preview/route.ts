import { randomBytes, randomUUID } from "node:crypto";
import { NextRequest } from "next/server";
import { previewEnabled } from "@/lib/preview";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  privateResponse,
  sessionResponse,
} from "@/lib/auth-server";
import {
  authDatabase,
  consumeAuthLimit,
  type AccountRow,
} from "@/lib/auth-store";

export async function POST(request: NextRequest) {
  try {
    if (!previewEnabled()) throw new AuthError("not_found", 404);
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    if (current) return privateResponse(current.session);
    if (!consumeAuthLimit("preview:global", 60, 900_000))
      throw new AuthError("try_later", 429);
    const db = authDatabase();
    // Preview identities have no usable credentials and expire with their demo data.
    db.exec(
      "CREATE TABLE IF NOT EXISTS preview_accounts(user_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, expires_at INTEGER NOT NULL)",
    );
    const expired = db
      .prepare("SELECT user_id FROM preview_accounts WHERE expires_at<=?")
      .all(Date.now()) as { user_id: string }[];
    for (const row of expired)
      db.prepare("DELETE FROM accounts WHERE id=?").run(row.user_id);
    const id = randomUUID();
    const account: AccountRow = {
      id,
      email: `${id}@preview.invalid`,
      phone_number: null,
      display_name: "UI preview",
      password_hash: randomBytes(64).toString("hex"),
      password_salt: randomBytes(16).toString("hex"),
    };
    db.prepare(
      "INSERT INTO accounts(id,email,phone_number,display_name,password_hash,password_salt,created_at) VALUES(?,?,?,?,?,?,?)",
    ).run(
      id,
      account.email,
      null,
      account.display_name,
      account.password_hash,
      account.password_salt,
      Date.now(),
    );
    db.prepare(
      "INSERT INTO preview_accounts(user_id,expires_at) VALUES(?,?)",
    ).run(id, Date.now() + 86400000);
    return await sessionResponse(account, request, 201);
  } catch (error) {
    return authFailure(error);
  }
}
