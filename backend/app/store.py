"""SQLite store. Every request uses a short independent transaction."""
import json
import sqlite3
from pathlib import Path
from uuid import uuid4


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY, username TEXT NOT NULL, expires REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS objects (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, owner TEXT NOT NULL,
                    payload TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE INDEX IF NOT EXISTS object_lookup ON objects(kind, owner);
                CREATE TABLE IF NOT EXISTS knowledge_vectors (
                    chunk_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    vector BLOB NOT NULL,
                    dimensions INTEGER NOT NULL,
                    embedding_model TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES objects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS vector_document ON knowledge_vectors(document_id);
                CREATE TABLE IF NOT EXISTS knowledge_indexes (
                    document_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES objects(id) ON DELETE CASCADE
                );
                PRAGMA user_version=2;
            ''')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        return db

    def create(self, kind, owner, payload):
        oid = uuid4().hex
        with self.connect() as db:
            db.execute('INSERT INTO objects(id,kind,owner,payload) VALUES(?,?,?,?)',
                       (oid, kind, owner, json.dumps(payload, ensure_ascii=False)))
        return self.get(oid)

    def get(self, oid):
        with self.connect() as db:
            row = db.execute('SELECT * FROM objects WHERE id=?', (oid,)).fetchone()
        return self.decode(row) if row else None

    @staticmethod
    def decode(row):
        return {'id': row['id'], 'kind': row['kind'], 'owner': row['owner'],
                'created': row['created'], **json.loads(row['payload'])}

    def list(self, kind, owner=None):
        with self.connect() as db:
            if owner is None:
                rows = db.execute('SELECT * FROM objects WHERE kind=? ORDER BY rowid DESC', (kind,)).fetchall()
            else:
                rows = db.execute('SELECT * FROM objects WHERE kind=? AND owner=? ORDER BY rowid DESC', (kind, owner)).fetchall()
        return [self.decode(r) for r in rows]

    def update(self, oid, payload):
        with self.connect() as db:
            db.execute('UPDATE objects SET payload=? WHERE id=?', (json.dumps(payload, ensure_ascii=False), oid))
        return self.get(oid)

    def approve(self, oid):
        # CAS: concurrent review/edit cannot silently overwrite another transition.
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload FROM objects WHERE id=?', (oid,)).fetchone()
            data = json.loads(row['payload'])
            if data['status'] != 'pending':
                return False
            data['status'] = 'approved'
            db.execute('UPDATE objects SET payload=? WHERE id=?', (json.dumps(data, ensure_ascii=False), oid))
        return True

    def recover(self):
        for run in self.list('run'):
            if run['status'] in ('queued', 'running'):
                self.update(run['id'], {k: v for k, v in run.items() if k not in ('id', 'kind', 'owner', 'created')} | {
                    'status': 'failed', 'error': '服务已重启，请重新生成。'})
