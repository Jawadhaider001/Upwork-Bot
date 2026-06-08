import sqlite3
from datetime import datetime

class DatabaseManager:
    def __init__(self, db_path="upwork_jobs.db"):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=20)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        conn = self._get_connection()
        # Adding indexing for lightning speed search
        conn.execute('''CREATE TABLE IF NOT EXISTS jobs 
                        (id TEXT PRIMARY KEY, title TEXT, budget TEXT, 
                        category TEXT, description TEXT, link TEXT, date_found TEXT)''')
        conn.execute("CREATE INDEX IF NOT EXISTS idx_job_id ON jobs(id)")
        
        # Table for Automated Keyword Management (Future Proof)
        conn.execute('''CREATE TABLE IF NOT EXISTS keyword_settings 
                          (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                           keyword TEXT, channel_id TEXT, webhook_url TEXT, is_active INTEGER DEFAULT 1)''')
        conn.commit()
        conn.close()

    def is_job_new(self, job_id):
        conn = self._get_connection()
        res = conn.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone()
        conn.close()
        return res is None

    def save_job(self, data):
        conn = self._get_connection()
        try:
            conn.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?)", data)
            conn.commit()
        except sqlite3.IntegrityError:
            pass
        finally:
            conn.close()