import "server-only";
import {
  createCipheriv,
  createDecipheriv,
  createHmac,
  randomBytes,
} from "node:crypto";
import { authDatabase, signingKey } from "./auth-store";
import {
  featureStateSchema,
  type FeatureCommand,
  type FeatureState,
} from "@/types/features";
import {
  applyFeatureCommand,
  expireActivities,
  FeatureError,
  initialFeatures,
} from "./feature-model";

type Stored = { state: FeatureState; receipts: string[] };
function database() {
  const db = authDatabase();
  db.exec(
    `CREATE TABLE IF NOT EXISTS feature_workspaces(user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, expires_at INTEGER NOT NULL);`,
  );
  const existing = db
    .prepare(
      "SELECT sql FROM sqlite_master WHERE type='table' AND name='feature_workspaces'",
    )
    .get() as { sql?: string } | undefined;
  if (existing?.sql && /REFERENCES\s+accounts/i.test(existing.sql)) {
    db.exec(`
      CREATE TABLE feature_workspaces_new(user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, expires_at INTEGER NOT NULL);
      INSERT INTO feature_workspaces_new(user_id, payload, expires_at)
        SELECT user_id, payload, expires_at FROM feature_workspaces;
      DROP TABLE feature_workspaces;
      ALTER TABLE feature_workspaces_new RENAME TO feature_workspaces;
    `);
  }
  return db;
}
function key(userId: string) {
  return createHmac("sha256", signingKey())
    .update(`adey-demo-features-v1:${userId}`)
    .digest();
}
function encode(userId: string, value: Stored) {
  const iv = randomBytes(12),
    cipher = createCipheriv("aes-256-gcm", key(userId), iv);
  cipher.setAAD(Buffer.from(userId));
  const encrypted = Buffer.concat([
    cipher.update(JSON.stringify(value), "utf8"),
    cipher.final(),
  ]);
  return Buffer.concat([iv, cipher.getAuthTag(), encrypted]).toString("base64");
}
function decode(userId: string, payload: string): Stored {
  const bytes = Buffer.from(payload, "base64"),
    decipher = createDecipheriv(
      "aes-256-gcm",
      key(userId),
      bytes.subarray(0, 12),
    );
  decipher.setAAD(Buffer.from(userId));
  decipher.setAuthTag(bytes.subarray(12, 28));
  const data = JSON.parse(
    Buffer.concat([
      decipher.update(bytes.subarray(28)),
      decipher.final(),
    ]).toString("utf8"),
  );
  return {
    state: featureStateSchema.parse(data.state),
    receipts: data.receipts,
  };
}
function read(userId: string): Stored {
  const db = database();
  db.prepare("DELETE FROM feature_workspaces WHERE expires_at<=?").run(
    Date.now(),
  );
  const row = db
    .prepare("SELECT payload FROM feature_workspaces WHERE user_id=?")
    .get(userId) as { payload: string } | undefined;
  const value = row
    ? decode(userId, row.payload)
    : { state: initialFeatures(), receipts: [] };
  value.state = expireActivities(value.state);
  return value;
}
export function getFeatures(userId: string) {
  return read(userId).state;
}
export function updateFeatures(
  userId: string,
  command: FeatureCommand,
  version: number,
  requestId: string,
): FeatureState {
  const db = database();
  db.exec("BEGIN IMMEDIATE");
  try {
    const value = read(userId);
    if (value.receipts.includes(requestId)) {
      db.exec("COMMIT");
      return value.state;
    }
    if (value.state.version !== version) throw new FeatureError("changed", 409);
    value.state = applyFeatureCommand(value.state, command);
    value.state.version = version + 1;
    value.receipts = [...value.receipts, requestId].slice(-100);
    // Reset/withdrawal removes all account workspace data, retaining only a versioned tombstone until expiry.
    const payload = encode(userId, value);
    if (Buffer.byteLength(payload) > 1_000_000)
      throw new FeatureError("demo_limit_reached", 413);
    db.prepare(
      "INSERT INTO feature_workspaces(user_id,payload,expires_at) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,expires_at=excluded.expires_at",
    ).run(userId, payload, value.state.expiresAt);
    db.exec("COMMIT");
    return value.state;
  } catch (error) {
    db.exec("ROLLBACK");
    throw error;
  }
}
