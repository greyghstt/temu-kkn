import sqlite3
import tempfile
import unittest
from pathlib import Path
from deploy.semantic_snapshot import publish

class SnapshotTest(unittest.TestCase):
    def test_wal_snapshot_is_consistent_standalone_and_replaced(self):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/"radar.sqlite"; dest=Path(td)/"radar-semantic.sqlite"
            db=sqlite3.connect(source)
            try:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("CREATE TABLE facts(value)")
                db.execute("INSERT INTO facts VALUES('old')");db.commit()
                publish(source,dest)
                self.assertEqual(dest.stat().st_mode&0o777,0o600)
                reader=sqlite3.connect(dest.as_uri()+"?mode=ro",uri=True)
                try:
                    self.assertEqual(reader.execute("PRAGMA journal_mode").fetchone()[0],"delete")
                    db.execute("UPDATE facts SET value='new'");db.commit()
                    publish(source,dest)
                    self.assertEqual(reader.execute("SELECT value FROM facts").fetchone()[0],"old")
                    with sqlite3.connect(dest.as_uri()+"?mode=ro",uri=True) as current:
                        self.assertEqual(current.execute("SELECT value FROM facts").fetchone()[0],"new")
                finally:reader.close()
                self.assertFalse(Path(str(dest)+"-wal").exists())
                self.assertFalse(Path(str(dest)+"-shm").exists())
                with self.assertRaises(ValueError):publish(source,source)
            finally:db.close()
