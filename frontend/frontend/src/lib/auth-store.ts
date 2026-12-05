import "server-only";
import { DatabaseSync } from "node:sqlite";
import { chmodSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  createCipheriv,
  createDecipheriv,
  createHmac,
  randomBytes,
  scrypt,
  timingSafeEqual,
} from "node:crypto";
import type { AuthUser } from "../types/auth";
import { previewEnabled } from "./preview";

export interface AccountRow {
  id: string;
  email: string | null;
  phone_number: string | null;
  display_name: string | null;
  password_hash: string;
  password_salt: string;
}

export interface BffSessionRow {
  id: string;
  subject_type: "user" | "guest";
  user_id: string;
  public_profile_id: string | null;
  pseudonym_handle: string | null;
  display_name: string | null;
  email: string | null;
  phone_number: string | null;
  roles_json: string;
  is_fayda_verified: number;
  safety_pledge_accepted_at: string | null;
  preferred_lang: string;
  camouflage_enabled: number;
  access_token_enc: string;
  refresh_token_enc: string | null;
  access_expires_at: number;
  expires_at: number;
}

// All preview accounts and feature/community data stay outside the normal store.
const dataDirectory = () => {
  const base = resolve(
    /*turbopackIgnore: true*/ process.env.ADEY_AUTH_DATA_DIR || ".adey-auth",
  );
  return previewEnabled() ? resolve(/*turbopackIgnore: true*/ base, "ui-preview") : base;
};

/** Production must supply a stable secret and persistent disk/shared database. */
export function signingKey(): Uint8Array {
  const configured = process.env.ADEY_AUTH_SECRET;
  if (configured !== undefined) {
    if (!/^[a-f0-9]{64}$/iu.test(configured)) {
      throw new Error("ADEY_AUTH_SECRET must be 32 random bytes encoded as hex.");
    }
    return Buffer.from(configured, "hex");
  }
  if (process.env.NODE_ENV === "production") {
    throw new Error("ADEY_AUTH_SECRET is required in production.");
  }
  const directory = dataDirectory();
  mkdirSync(directory, { recursive: true, mode: 0o700 });
  const file = resolve(directory, "development-signing-key");
  try {
    writeFileSync(file, randomBytes(32), { flag: "wx", mode: 0o600 });
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "EEXIST") throw error;
  }
  const key = readFileSync(file);
  if (key.length !== 32) throw new Error("Invalid development signing key.");
  return key;
}

function tokenEncryptionKey(): Buffer {
  return createHmac("sha256", signingKey()).update("bff-token-encryption-v1").digest();
}

export function encryptSecret(plaintext: string): string {
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", tokenEncryptionKey(), iv);
  const encrypted = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);
  const tag = cipher.getAuthTag();
  return `${iv.toString("base64url")}.${tag.toString("base64url")}.${encrypted.toString("base64url")}`;
}

export function decryptSecret(encoded: string): string {
  const parts = encoded.split(".");
  if (parts.length !== 3) throw new Error("Malformed encrypted token.");
  const [ivB64, tagB64, dataB64] = parts;
  const decipher = createDecipheriv(
    "aes-256-gcm",
    tokenEncryptionKey(),
    Buffer.from(ivB64, "base64url"),
  );
  decipher.setAuthTag(Buffer.from(tagB64, "base64url"));
  const plain = Buffer.concat([
    decipher.update(Buffer.from(dataB64, "base64url")),
    decipher.final(),
  ]);
  return plain.toString("utf8");
}

const databases = new Map<string, DatabaseSync>();
export function authDatabase(): DatabaseSync {
  const directory = dataDirectory();
  const existing = databases.get(directory);
  if (existing) return existing;
  mkdirSync(directory, { recursive: true, mode: 0o700 });
  chmodSync(directory, 0o700);
  const file = resolve(directory, "accounts.sqlite");
  const db = new DatabaseSync(file);
  chmodSync(file, 0o600);
  db.exec(`
    PRAGMA journal_mode=WAL;
    PRAGMA foreign_keys=ON;
    PRAGMA busy_timeout=5000;
    CREATE TABLE IF NOT EXISTS accounts (
      id TEXT PRIMARY KEY, email TEXT UNIQUE, phone_number TEXT UNIQUE,
      display_name TEXT, password_hash TEXT NOT NULL, password_salt TEXT NOT NULL,
      created_at INTEGER NOT NULL,
      CHECK ((email IS NOT NULL AND phone_number IS NULL) OR (email IS NULL AND phone_number IS NOT NULL))
    );
    CREATE TABLE IF NOT EXISTS auth_sessions (
      id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
      expires_at INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS auth_session_expiry ON auth_sessions(expires_at);
    CREATE TABLE IF NOT EXISTS bff_sessions (
      id TEXT PRIMARY KEY,
      subject_type TEXT NOT NULL,
      user_id TEXT NOT NULL,
      public_profile_id TEXT,
      pseudonym_handle TEXT,
      display_name TEXT,
      email TEXT,
      phone_number TEXT,
      roles_json TEXT NOT NULL,
      is_fayda_verified INTEGER NOT NULL DEFAULT 0,
      safety_pledge_accepted_at TEXT,
      preferred_lang TEXT NOT NULL DEFAULT 'en',
      camouflage_enabled INTEGER NOT NULL DEFAULT 0,
      access_token_enc TEXT NOT NULL,
      refresh_token_enc TEXT,
      access_expires_at INTEGER NOT NULL,
      expires_at INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS bff_session_expiry ON bff_sessions(expires_at);
    CREATE TABLE IF NOT EXISTS auth_limits (
      bucket TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires_at INTEGER NOT NULL
    );
  `);
  databases.set(directory, db);
  return db;
}

export function saveBffSession(row: BffSessionRow): void {
  const db = authDatabase();
  db.prepare("DELETE FROM bff_sessions WHERE expires_at <= ?").run(Date.now());
  db.prepare(
    `INSERT INTO bff_sessions (
      id, subject_type, user_id, public_profile_id, pseudonym_handle, display_name,
      email, phone_number, roles_json, is_fayda_verified, safety_pledge_accepted_at,
      preferred_lang, camouflage_enabled, access_token_enc, refresh_token_enc,
      access_expires_at, expires_at
    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`,
  ).run(
    row.id,
    row.subject_type,
    row.user_id,
    row.public_profile_id,
    row.pseudonym_handle,
    row.display_name,
    row.email,
    row.phone_number,
    row.roles_json,
    row.is_fayda_verified,
    row.safety_pledge_accepted_at,
    row.preferred_lang,
    row.camouflage_enabled,
    row.access_token_enc,
    row.refresh_token_enc,
    row.access_expires_at,
    row.expires_at,
  );
}

export function getBffSession(id: string, userId: string): BffSessionRow | undefined {
  return authDatabase()
    .prepare("SELECT * FROM bff_sessions WHERE id=? AND user_id=? AND expires_at>?")
    .get(id, userId, Date.now()) as BffSessionRow | undefined;
}

export function updateBffSessionTokens(
  id: string,
  accessTokenEnc: string,
  refreshTokenEnc: string | null,
  accessExpiresAt: number,
  rolesJson?: string,
): void {
  if (rolesJson !== undefined) {
    authDatabase()
      .prepare(
        "UPDATE bff_sessions SET access_token_enc=?, refresh_token_enc=?, access_expires_at=?, roles_json=? WHERE id=?",
      )
      .run(accessTokenEnc, refreshTokenEnc, accessExpiresAt, rolesJson, id);
  } else {
    authDatabase()
      .prepare(
        "UPDATE bff_sessions SET access_token_enc=?, refresh_token_enc=?, access_expires_at=? WHERE id=?",
      )
      .run(accessTokenEnc, refreshTokenEnc, accessExpiresAt, id);
  }
}

export function updateBffSessionMeta(
  id: string,
  patch: {
    safetyPledgeAcceptedAt?: string | null;
    preferredLang?: string;
    camouflageEnabled?: boolean;
    pseudonymHandle?: string | null;
  },
): void {
  const fields: string[] = [];
  const values: Array<string | number | null> = [];
  if (patch.safetyPledgeAcceptedAt !== undefined) {
    fields.push("safety_pledge_accepted_at=?");
    values.push(patch.safetyPledgeAcceptedAt);
  }
  if (patch.preferredLang !== undefined) {
    fields.push("preferred_lang=?");
    values.push(patch.preferredLang);
  }
  if (patch.camouflageEnabled !== undefined) {
    fields.push("camouflage_enabled=?");
    values.push(patch.camouflageEnabled ? 1 : 0);
  }
  if (patch.pseudonymHandle !== undefined) {
    fields.push("pseudonym_handle=?");
    values.push(patch.pseudonymHandle);
  }
  if (!fields.length) return;
  values.push(id);
  authDatabase().prepare(`UPDATE bff_sessions SET ${fields.join(", ")} WHERE id=?`).run(...values);
}

export function deleteBffSession(id: string): void {
  authDatabase().prepare("DELETE FROM bff_sessions WHERE id=?").run(id);
}

export function bffSessionToAuthUser(row: BffSessionRow): AuthUser {
  let roles: string[] = [];
  try {
    const parsed = JSON.parse(row.roles_json);
    if (Array.isArray(parsed)) roles = parsed.filter((r): r is string => typeof r === "string");
  } catch {
    roles = [];
  }
  return {
    id: row.user_id,
    displayName: row.display_name ?? row.pseudonym_handle,
    email: row.email,
    phoneNumber: row.phone_number,
    isGuest: row.subject_type === "guest",
    roles,
    publicProfileId: row.public_profile_id,
    pseudonymHandle: row.pseudonym_handle,
    isFaydaVerified: Boolean(row.is_fayda_verified),
    safetyPledgeAcceptedAt: row.safety_pledge_accepted_at,
    preferredLang: row.preferred_lang || "en",
  };
}

/** Persistent limits use keyed hashes; credentials and addresses are not logged. */
export function consumeAuthLimit(bucket: string, maximum: number, periodMs: number): boolean {
  const now = Date.now(), db = authDatabase();
  db.prepare("DELETE FROM auth_limits WHERE expires_at <= ?").run(now);
  db.prepare("DELETE FROM auth_sessions WHERE expires_at <= ?").run(now);
  db.prepare("DELETE FROM bff_sessions WHERE expires_at <= ?").run(now);
  const key = createHmac("sha256", signingKey()).update(`${bucket}:${Math.floor(now / periodMs)}`).digest("hex");
  const result = db.prepare(`INSERT INTO auth_limits(bucket,hits,expires_at) VALUES(?,1,?)
    ON CONFLICT(bucket) DO UPDATE SET hits=hits+1 RETURNING hits`).get(key, now + periodMs * 2) as { hits: number };
  return result.hits <= maximum;
}

function derivePassword(password: string, salt: string): Promise<Buffer> {
  return new Promise((resolve, reject) => scrypt(password, salt, 64,
    { N: 32768, r: 8, p: 1, maxmem: 64 * 1024 * 1024 },
    (error, key) => error ? reject(error) : resolve(key)));
}

export async function hashPassword(password: string) {
  const salt = randomBytes(16).toString("hex");
  return { salt, hash: (await derivePassword(password, salt)).toString("hex") };
}

export async function verifyPassword(password: string, account: AccountRow | undefined): Promise<boolean> {
  // Missing accounts incur the same password-derivation work as existing accounts.
  const actual = await derivePassword(password, account?.password_salt ?? "0".repeat(32));
  const expected = account ? Buffer.from(account.password_hash, "hex") : Buffer.alloc(64);
  return timingSafeEqual(actual, expected) && account !== undefined;
}

export function publicUser(row: AccountRow): AuthUser {
  return {
    id: row.id,
    displayName: row.display_name,
    email: row.email,
    phoneNumber: row.phone_number,
    isGuest: false,
    roles: ["user"],
    publicProfileId: null,
    pseudonymHandle: row.display_name,
    isFaydaVerified: false,
    safetyPledgeAcceptedAt: null,
    preferredLang: "en",
  };
}
