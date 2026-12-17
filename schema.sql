-- SIBANTUAN schema (SQLite, 3NF). Pola query dulu: lihat docs/03-ARSITEKTUR-DATABASE.md
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','supervisor','agen','pemohon')),
  department TEXT NOT NULL DEFAULT '', is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS categories(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '', is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS tickets(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
  requester_id INTEGER NOT NULL REFERENCES users(id),
  category_id INTEGER NOT NULL REFERENCES categories(id),
  assignee_id INTEGER REFERENCES users(id),
  title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  channel TEXT NOT NULL DEFAULT 'WEB' CHECK(channel IN ('WEB','EMAIL','TELEPON','CHAT','WALKIN')),
  priority TEXT NOT NULL DEFAULT 'SEDANG'
    CHECK(priority IN ('RENDAH','SEDANG','TINGGI','KRITIS')),
  status TEXT NOT NULL DEFAULT 'BARU'
    CHECK(status IN ('BARU','DITUGASKAN','DIPROSES','MENUNGGU','SELESAI','DITUTUP','DIBATALKAN')),
  sla_hours INTEGER NOT NULL CHECK(sla_hours>0),
  created_at TEXT NOT NULL, sla_due_at TEXT NOT NULL,
  first_response_at TEXT, resolved_at TEXT, closed_at TEXT,
  resolution_note TEXT NOT NULL DEFAULT '',
  reopen_count INTEGER NOT NULL DEFAULT 0 CHECK(reopen_count>=0),
  satisfaction INTEGER CHECK(satisfaction BETWEEN 1 AND 5));
CREATE TABLE IF NOT EXISTS ticket_comments(
  id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
  user_id INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL,
  is_internal INTEGER NOT NULL DEFAULT 0 CHECK(is_internal IN (0,1)),
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS kb_articles(
  id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL REFERENCES categories(id),
  author_id INTEGER NOT NULL REFERENCES users(id),
  title TEXT NOT NULL, body TEXT NOT NULL,
  is_published INTEGER NOT NULL DEFAULT 1 CHECK(is_published IN (0,1)),
  view_count INTEGER NOT NULL DEFAULT 0 CHECK(view_count>=0),
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
  entity TEXT NOT NULL, entity_id INTEGER, detail TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
-- Index hanya untuk kolom WHERE/JOIN/ORDER BY nyata
CREATE INDEX IF NOT EXISTS idx_tickets_status_sla ON tickets(status,sla_due_at);
CREATE INDEX IF NOT EXISTS idx_tickets_assignee_status ON tickets(assignee_id,status);
CREATE INDEX IF NOT EXISTS idx_tickets_requester_created ON tickets(requester_id,created_at);
CREATE INDEX IF NOT EXISTS idx_tickets_category_status ON tickets(category_id,status);
CREATE INDEX IF NOT EXISTS idx_tickets_priority_status ON tickets(priority,status);
CREATE INDEX IF NOT EXISTS idx_tickets_created ON tickets(created_at);
CREATE INDEX IF NOT EXISTS idx_comments_ticket ON ticket_comments(ticket_id,created_at);
CREATE INDEX IF NOT EXISTS idx_kb_category_pub ON kb_articles(category_id,is_published);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);
