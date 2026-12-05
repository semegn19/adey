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
const database = authDatabase;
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
async function read(userId: string): Promise<Stored> {
  const db = database();
  await db
    .prepare("DELETE FROM feature_workspaces WHERE expires_at<=?")
    .run(Date.now());
  const row = (await db
    .prepare("SELECT payload FROM feature_workspaces WHERE user_id=?")
    .get(userId)) as { payload: string } | undefined;
  const value = row
    ? decode(userId, row.payload)
    : { state: initialFeatures(), receipts: [] };
  value.state = expireActivities(value.state);
  return value;
}
export async function getFeatures(userId: string) {
  return (await read(userId)).state;
}
export async function updateFeatures(
  userId: string,
  command: FeatureCommand,
  version: number,
  requestId: string,
): Promise<FeatureState> {
  const db = database();
  return db.transaction(async () => {
    const value = await read(userId);
    if (value.receipts.includes(requestId)) {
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
    await db
      .prepare(
        "INSERT INTO feature_workspaces(user_id,payload,expires_at) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,expires_at=excluded.expires_at",
      )
      .run(userId, payload, value.state.expiresAt);
    return value.state;
  }, `features:${userId}`);
}
