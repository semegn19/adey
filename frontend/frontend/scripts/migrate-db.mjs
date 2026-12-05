import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import nextEnv from "@next/env";
import pg from "pg";
import { databaseConfig, databaseSchema } from "../src/lib/database.ts";

export async function migrateDatabase() {
  const schema = databaseSchema();
  const client = new pg.Client({
    ...databaseConfig(),
    connectionTimeoutMillis: 60_000,
    query_timeout: 60_000,
  });
  try {
    await client.connect();
    await client.query("BEGIN");
    await client.query(
      "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
      [`${schema}:migrate`],
    );
    await client.query(`CREATE SCHEMA IF NOT EXISTS "${schema}"`);
    await client.query(`REVOKE ALL ON SCHEMA "${schema}" FROM PUBLIC`);
    await client.query("SELECT set_config('search_path', $1, true)", [
      `"${schema}", pg_catalog`,
    ]);
    await client.query(
      "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at BIGINT NOT NULL)",
    );
    const version = "001_frontend_storage";
    const applied = await client.query(
      "SELECT 1 FROM schema_migrations WHERE version=$1",
      [version],
    );
    if (!applied.rowCount) {
      const sql = await readFile(
        new URL("../migrations/001_frontend_storage.sql", import.meta.url),
        "utf8",
      );
      await client.query(sql);
      await client.query("INSERT INTO schema_migrations VALUES ($1, $2)", [
        version,
        Date.now(),
      ]);
    }
    // This schema is server-only; Supabase's browser-facing roles must not see sessions.
    await client.query(
      `REVOKE ALL ON ALL TABLES IN SCHEMA "${schema}" FROM PUBLIC`,
    );
    const roles = await client.query(
      "SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')",
    );
    for (const { rolname } of roles.rows) {
      await client.query(`REVOKE ALL ON SCHEMA "${schema}" FROM "${rolname}"`);
      await client.query(
        `REVOKE ALL ON ALL TABLES IN SCHEMA "${schema}" FROM "${rolname}"`,
      );
    }
    await client.query("COMMIT");
    return schema;
  } catch (error) {
    await client.query("ROLLBACK").catch(() => {});
    throw error;
  } finally {
    await client.end();
  }
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  nextEnv.loadEnvConfig(process.cwd());
  try {
    const schema = await migrateDatabase();
    console.log(`Frontend PostgreSQL schema ready: ${schema}`);
  } catch (error) {
    // Driver messages may include credentials, addresses, or SQL values.
    const code =
      typeof error?.code === "string" && /^[A-Z0-9_]{2,50}$/.test(error.code)
        ? error.code
        : /timeout|timed out/i.test(error?.message ?? "")
          ? "CONNECTION_TIMEOUT"
          : "connection_or_configuration_error";
    console.error(
      `Frontend migration failed (${code}). Check DATABASE_URL, TLS trust, and database permissions.`,
    );
    process.exitCode = 1;
  }
}
