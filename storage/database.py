import json, os, sqlite3, threading
from datetime import datetime

class Database:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path, self.lock = path, threading.Lock()
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS snapshots (id INTEGER PRIMARY KEY, created_at TEXT, payload TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, created_at TEXT, kind TEXT, message TEXT, node_id TEXT)")
    def connect(self): return sqlite3.connect(self.path)
    def snapshot(self, payload):
        with self.lock, self.connect() as db:
            db.execute("INSERT INTO snapshots(created_at,payload) VALUES(?,?)", (datetime.now().isoformat(timespec="seconds"), json.dumps(payload)))
    def event(self, kind, message, node_id=None):
        stamp = datetime.now().isoformat(timespec="seconds")
        with self.lock, self.connect() as db:
            db.execute("INSERT INTO events(created_at,kind,message,node_id) VALUES(?,?,?,?)", (stamp, kind, message, node_id))
        return {"time": stamp, "kind": kind, "message": message, "node_id": node_id}
    def events(self, limit=80):
        with self.lock, self.connect() as db:
            rows=db.execute("SELECT created_at,kind,message,node_id FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"time":r[0],"kind":r[1],"message":r[2],"node_id":r[3]} for r in rows]
    def snapshots(self, limit=20):
        with self.lock, self.connect() as db:
            rows=db.execute("SELECT id,created_at,payload FROM snapshots ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"id":r[0],"time":r[1],"nodes":len(json.loads(r[2]).get("nodes",{}))} for r in rows]
