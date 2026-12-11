import hashlib
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / ".walgit"


def connect():
    if password_file := os.getenv("WALGIT_DB_PASSWORD_FILE"):
        connection = psycopg.connect(host=os.environ["WALGIT_DB_HOST"], dbname="walgit",
                                     user="walgit", password=Path(password_file).read_text().strip(),
                                     connect_timeout=5, row_factory=dict_row)
    else:
        connection = psycopg.connect(host=str(LOCAL / "socket"), dbname="walgit",
                                     user="walgit", row_factory=dict_row)
    connection.isolation_level = psycopg.IsolationLevel.READ_COMMITTED
    return connection


def password_hash(password, salt):
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return salt + "." + digest.hex()


def initialize():
    import secrets
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(34803)")
        indexes = (ROOT / "backend/indexes.sql").read_text()
        if db.execute("SELECT to_regclass('public.organizations') AS t").fetchone()["t"]:
            db.execute(indexes)
            return
        db.execute((ROOT / "backend/schema.sql").read_text())
        db.execute(indexes)
        db.execute("INSERT INTO roles VALUES ('reader',1,'Reader'),('writer',2,'Writer'),('admin',3,'Admin')")
        hosted = os.getenv("WALGIT_DEMO_PASSWORD_FILE")
        password_file = Path(hosted) if hosted else LOCAL / "demo-password"
        if not hosted and not password_file.exists():
            password_file.write_text(secrets.token_urlsafe(14))
        password = password_file.read_text().strip()
        for email, name in [('prajwal','Prajwal Shah'),('ada','Ada Chen'),('morgan','Morgan Lee'),('theo','Theo Brooks')]:
            digest = password_hash(password, os.urandom(16).hex()) if email in ('prajwal','ada') else None
            db.execute("INSERT INTO users(email,name,password_hash) VALUES (%s,%s,%s)",
                       (email+'@walgit.local', name, digest))
        for org in ('Walgit Labs','Sandbox'):
            oid = db.execute("INSERT INTO organizations(name) VALUES (%s) RETURNING id",(org,)).fetchone()['id']
            db.execute("INSERT INTO memberships SELECT %s,id,email='prajwal@walgit.local' FROM users WHERE %s OR email='prajwal@walgit.local'", (oid,org=='Walgit Labs'))
        for slug, desc, internal in [('wal-engine','Ordered ref publication and recovery.',False),('cache-node','Replica cache and pack materialization.',False),('operator-guide','Runbooks for the storage team.',True)]:
            db.execute("INSERT INTO repositories(org_id,slug,description,internal) SELECT id,%s,%s,%s FROM organizations WHERE name='Walgit Labs'", (slug,desc,internal))
        db.execute("""INSERT INTO grants(org_id,repo_id,user_id,role)
            SELECT r.org_id,r.id,u.id,'writer' FROM repositories r,users u
            WHERE r.slug='cache-node' AND u.email='ada@walgit.local'""")


if __name__ == '__main__':
    initialize()
