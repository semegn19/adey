import "server-only";
import { AsyncLocalStorage } from "node:async_hooks";
import { rootCertificates } from "node:tls";
import pg, { type PoolClient, type QueryResultRow } from "pg";
import { SUPABASE_CA } from "./supabase-ca";
import { configurationError } from "./server-diagnostics";

type Value = string | number | null;
const context = new AsyncLocalStorage<{ client: PoolClient; schema: string }>();
let pool: pg.Pool | undefined;

export function databaseSchema(): string {
  const base = process.env.ADEY_DATABASE_SCHEMA || "adey_web";
  if (
    !/^[a-z][a-z0-9_]{0,49}$/.test(base) ||
    ["public", "auth", "storage", "pg_catalog", "information_schema"].includes(
      base,
    ) ||
    base.startsWith("pg_")
  ) {
    throw configurationError("INVALID_ADEY_DATABASE_SCHEMA");
  }
  return process.env.NODE_ENV === "development" &&
    process.env.ADEY_UI_PREVIEW === "true"
    ? `${base}_preview`
    : base;
}

/** Accept the SQLAlchemy URL used by FastAPI without exposing it to the browser. */
export function databaseConfig() {
  const raw = process.env.DATABASE_URL;
  if (!raw) throw configurationError("MISSING_DATABASE_URL");
  let url: URL;
  try {
    url = new URL(raw.replace(/^postgresql\+asyncpg:/, "postgresql:"));
  } catch {
    throw configurationError("INVALID_DATABASE_URL");
  }
  if (!["postgres:", "postgresql:"].includes(url.protocol)) {
    throw configurationError("INVALID_DATABASE_URL");
  }
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  const supabase =
    url.hostname.endsWith(".pooler.supabase.com") ||
    url.hostname.endsWith(".supabase.co");
  const customCa = process.env.DATABASE_SSL_CA?.replace(/\\n/g, "\n");
  // Do not let sslmode=require replace verified TLS with rejectUnauthorized:false.
  for (const key of ["sslmode", "ssl", "sslcert", "sslkey", "sslrootcert"])
    url.searchParams.delete(key);
  return {
    connectionString: url.toString(),
    ssl: local
      ? (false as const)
      : {
          rejectUnauthorized: true,
          ca:
            customCa ??
            (supabase ? [...rootCertificates, SUPABASE_CA] : undefined),
        },
    // Each Vercel instance gets its own pool; keep its connection footprint small.
    max: 1,
    connectionTimeoutMillis: 30_000,
    idleTimeoutMillis: 10_000,
    allowExitOnIdle: true,
    statement_timeout: 15_000,
    query_timeout: 20_000,
  };
}

export function databasePool(): pg.Pool {
  if (!pool) {
    pool = new pg.Pool(databaseConfig());
    pool.on("error", () =>
      console.error("[adey:database] idle_connection_failed"),
    );
  }
  return pool;
}

function normalizeRow(row: QueryResultRow, fields: pg.FieldDef[]) {
  // Millisecond timestamps exceed int4; refuse unsafe precision loss for int8.
  for (const field of fields) {
    if (field.dataTypeID === 20 && row[field.name] !== null) {
      const value = Number(row[field.name]);
      if (!Number.isSafeInteger(value))
        throw new Error("Database integer exceeds safe range.");
      row[field.name] = value;
    }
  }
  return row;
}

/** Only placeholders outside SQL string literals are rewritten. */
export function parameterize(sql: string): string {
  let index = 0;
  return sql.replace(/'(?:''|[^'])*'|"(?:""|[^"])*"|\?/g, (token) =>
    token === "?" ? `$${++index}` : token,
  );
}

async function transaction<T>(
  work: () => Promise<T>,
  lock?: string,
): Promise<T> {
  const schema = databaseSchema();
  const existing = context.getStore();
  if (existing) {
    if (existing.schema !== schema)
      throw new Error("Cannot change database schema in a transaction.");
    if (lock)
      await existing.client.query(
        "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
        [`${schema}:${lock}`],
      );
    return work();
  }
  const client = await databasePool().connect();
  let discardClient = false;
  try {
    await client.query("BEGIN");
    // Transaction-local settings also work with Supabase's transaction pooler.
    await client.query("SELECT set_config('search_path', $1, true)", [
      `"${schema}", pg_catalog`,
    ]);
    if (lock)
      await client.query(
        "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
        [`${schema}:${lock}`],
      );
    const result = await context.run({ client, schema }, work);
    await client.query("COMMIT");
    return result;
  } catch (error) {
    try {
      await client.query("ROLLBACK");
    } catch {
      discardClient = true;
    }
    throw error;
  } finally {
    client.release(discardClient);
  }
}

async function query(sql: string, values: Value[]) {
  return transaction(async () => {
    const result = await context
      .getStore()!
      .client.query(parameterize(sql), values);
    return {
      rows: result.rows.map((row) => normalizeRow(row, result.fields)),
      changes: result.rowCount ?? 0,
    };
  });
}

const store = {
  transaction,
  prepare(sql: string) {
    return {
      async get(...values: Value[]): Promise<unknown> {
        return (await query(sql, values)).rows[0];
      },
      async all(...values: Value[]): Promise<unknown[]> {
        return (await query(sql, values)).rows;
      },
      async run(...values: Value[]): Promise<{ changes: number }> {
        return { changes: (await query(sql, values)).changes };
      },
    };
  },
};

export function database() {
  return store;
}

export async function closeDatabase(): Promise<void> {
  const closing = pool;
  pool = undefined;
  await closing?.end();
}
