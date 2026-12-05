-- Applied inside the private frontend schema by scripts/migrate-db.mjs.

CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY, email TEXT UNIQUE, phone_number TEXT UNIQUE,
  display_name TEXT, password_hash TEXT NOT NULL, password_salt TEXT NOT NULL,
  created_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_sessions (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  expires_at BIGINT NOT NULL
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
  is_fayda_verified BIGINT NOT NULL DEFAULT 0,
  safety_pledge_accepted_at TEXT,
  preferred_lang TEXT NOT NULL DEFAULT 'en',
  camouflage_enabled BIGINT NOT NULL DEFAULT 0,
  access_token_enc TEXT NOT NULL,
  refresh_token_enc TEXT,
  access_expires_at BIGINT NOT NULL,
  expires_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS bff_session_expiry ON bff_sessions(expires_at);
CREATE TABLE IF NOT EXISTS auth_limits (
  bucket TEXT PRIMARY KEY, hits BIGINT NOT NULL, expires_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS community_profiles(user_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, code TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS community_memberships(user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, circle BIGINT NOT NULL, PRIMARY KEY(user_id,circle));
CREATE TABLE IF NOT EXISTS community_posts(id TEXT PRIMARY KEY, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, circle BIGINT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, created_at BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS community_post_time ON community_posts(circle,created_at);
CREATE TABLE IF NOT EXISTS community_replies(id TEXT PRIMARY KEY, post_id TEXT REFERENCES community_posts(id) ON DELETE CASCADE, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, body TEXT NOT NULL, created_at BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS community_reply_post ON community_replies(post_id,created_at);
CREATE TABLE IF NOT EXISTS community_likes(post_id TEXT REFERENCES community_posts(id) ON DELETE CASCADE, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, PRIMARY KEY(post_id,user_id));
CREATE TABLE IF NOT EXISTS community_blocks(owner TEXT REFERENCES accounts(id) ON DELETE CASCADE, member TEXT REFERENCES accounts(id) ON DELETE CASCADE, PRIMARY KEY(owner,member));
CREATE TABLE IF NOT EXISTS community_threads(id TEXT PRIMARY KEY, sender TEXT REFERENCES accounts(id) ON DELETE CASCADE, recipient TEXT REFERENCES accounts(id) ON DELETE CASCADE, pair TEXT UNIQUE NOT NULL, status TEXT NOT NULL, updated_at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS community_messages(id TEXT PRIMARY KEY, thread_id TEXT REFERENCES community_threads(id) ON DELETE CASCADE, user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, payload TEXT NOT NULL, created_at BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS community_message_time ON community_messages(thread_id,created_at);
CREATE TABLE IF NOT EXISTS community_connections(id TEXT PRIMARY KEY, sender TEXT REFERENCES accounts(id) ON DELETE CASCADE, recipient TEXT REFERENCES accounts(id) ON DELETE CASCADE, pair TEXT UNIQUE NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS community_grants(connection_id TEXT REFERENCES community_connections(id) ON DELETE CASCADE, owner TEXT REFERENCES accounts(id) ON DELETE CASCADE, until_at BIGINT NOT NULL, PRIMARY KEY(connection_id,owner));
CREATE TABLE IF NOT EXISTS community_positions(user_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, payload TEXT NOT NULL, expires_at BIGINT NOT NULL, captured_at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS community_reports(id TEXT PRIMARY KEY, owner TEXT REFERENCES accounts(id) ON DELETE CASCADE, member TEXT REFERENCES accounts(id) ON DELETE CASCADE, payload TEXT NOT NULL, created_at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS community_receipts(user_id TEXT REFERENCES accounts(id) ON DELETE CASCADE, request_id TEXT NOT NULL, created_at BIGINT NOT NULL, PRIMARY KEY(user_id,request_id));

CREATE TABLE IF NOT EXISTS feature_workspaces (
  user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, expires_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS preview_accounts (
  user_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
  expires_at BIGINT NOT NULL
);
