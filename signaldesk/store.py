"""Portable SQL repository; one transaction per tenant mutation."""
import contextlib
import hashlib
import json
import sqlite3
import time
from pathlib import Path

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS tenants (id TEXT PRIMARY KEY)""",
    """CREATE TABLE IF NOT EXISTS events (
       tenant TEXT NOT NULL REFERENCES tenants(id), channel TEXT NOT NULL, event_id TEXT NOT NULL,
       digest TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
       created DOUBLE PRECISION NOT NULL, available DOUBLE PRECISION NOT NULL, lease_until DOUBLE PRECISION,
       lease_token TEXT, result TEXT, PRIMARY KEY(tenant,channel,event_id))""",
    """CREATE TABLE IF NOT EXISTS leads (
       tenant TEXT NOT NULL REFERENCES tenants(id), id TEXT NOT NULL, email TEXT, handle TEXT,
       consent INTEGER NOT NULL, status TEXT NOT NULL, label TEXT NOT NULL, score INTEGER NOT NULL,
       facts TEXT NOT NULL, reasons TEXT NOT NULL, updated DOUBLE PRECISION NOT NULL,
       PRIMARY KEY(tenant,id))""",
    """CREATE TABLE IF NOT EXISTS identities (
       tenant TEXT NOT NULL, identity TEXT NOT NULL, lead_id TEXT NOT NULL,
       PRIMARY KEY(tenant,identity), FOREIGN KEY(tenant,lead_id) REFERENCES leads(tenant,id))""",
    """CREATE TABLE IF NOT EXISTS outbox (
       tenant TEXT NOT NULL, id TEXT NOT NULL, lead_id TEXT NOT NULL, kind TEXT NOT NULL,
       status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, available DOUBLE PRECISION NOT NULL,
       PRIMARY KEY(tenant,id), FOREIGN KEY(tenant,lead_id) REFERENCES leads(tenant,id))""",
    """CREATE TABLE IF NOT EXISTS bookings (
       tenant TEXT NOT NULL, lead_id TEXT NOT NULL, slot TEXT NOT NULL,
       PRIMARY KEY(tenant,lead_id), UNIQUE(tenant,slot),
       FOREIGN KEY(tenant,lead_id) REFERENCES leads(tenant,id))""",
    """CREATE TABLE IF NOT EXISTS audit (
       tenant TEXT NOT NULL REFERENCES tenants(id), seq INTEGER NOT NULL, at DOUBLE PRECISION NOT NULL,
       action TEXT NOT NULL, data TEXT NOT NULL, prev TEXT NOT NULL, digest TEXT NOT NULL,
       PRIMARY KEY(tenant,seq))""",
    "CREATE INDEX IF NOT EXISTS events_ready ON events(tenant,status,available,created)",
    "CREATE INDEX IF NOT EXISTS outbox_ready ON outbox(tenant,status,available)",
]

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def checksum(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

class DB:
    def __init__(self, url):
        self.url = url
        self.pg = url.startswith(("postgres://", "postgresql://"))
        if not self.pg:
            if not url.startswith("sqlite:///"):
                raise ValueError("Unsupported database URL")
            self.path = url[len("sqlite:///"):]
            if self.path == ":memory:":
                raise ValueError("Use a temporary file; independent worker connections must share storage")
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

    def connect(self):
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            return psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5)
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=15000")
        return c

    def execute(self, c, query, params=()):
        return c.execute(query.replace("?", "%s") if self.pg else query, params)

    def one(self, c, query, params=()):
        row = self.execute(c, query, params).fetchone()
        return dict(row) if row is not None else None

    def all(self, c, query, params=()):
        return [dict(r) for r in self.execute(c, query, params).fetchall()]

    @contextlib.contextmanager
    def tx(self, tenant=None, write=False):
        c = self.connect()
        try:
            if write:
                if not self.pg:
                    c.execute("BEGIN IMMEDIATE")
                elif tenant is not None:
                    self.execute(c, "SELECT id FROM tenants WHERE id=? FOR UPDATE", (tenant,))
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def init(self, tenants):
        with self.tx(write=True) as c:
            if self.pg:
                self.execute(c, "SELECT pg_advisory_xact_lock(77192451)")
            for sql in SCHEMA:
                self.execute(c, sql)
            for tenant in tenants:
                self.execute(c, "INSERT INTO tenants(id) VALUES(?) ON CONFLICT(id) DO NOTHING", (tenant,))

    def audit(self, c, tenant, action, data):
        prev = self.one(c, "SELECT seq,digest FROM audit WHERE tenant=? ORDER BY seq DESC LIMIT 1", (tenant,))
        seq = prev["seq"] + 1 if prev else 1
        at = time.time()
        prior = prev["digest"] if prev else "0" * 64
        digest = checksum([tenant, seq, at, action, data, prior])
        self.execute(c, "INSERT INTO audit VALUES(?,?,?,?,?,?,?)",
                     (tenant, seq, at, action, canonical(data), prior, digest))

    def audit_rows(self, tenant):
        # One SELECT is one consistent statement snapshot on both SQLite
        # and PostgreSQL, including PostgreSQL's default READ COMMITTED mode.
        with self.tx(tenant) as c:
            return self.all(c, "SELECT seq,at,action,data,prev,digest FROM audit WHERE tenant=? ORDER BY seq", (tenant,))

    def verify(self, tenant):
        return self.verify_rows(tenant, self.audit_rows(tenant))

    def verify_rows(self, tenant, rows):
        """Verify the complete, ordered snapshot without reading the database again."""
        prior = "0" * 64
        for seq, row in enumerate(rows, 1):
            if row["seq"] != seq or row["prev"] != prior or row["digest"] != checksum(
                    [tenant, seq, row["at"], row["action"], json.loads(row["data"]), prior]):
                return {"valid": False, "entries": len(rows), "first_invalid": seq}
            prior = row["digest"]
        return {"valid": True, "entries": len(rows), "head": prior}
