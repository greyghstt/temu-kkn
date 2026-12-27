import tempfile, unittest, sqlite3
from pathlib import Path
from deploy.vision_archive import check, commit, connect
from radar.media import waha_path


class VisionTests(unittest.TestCase):
    def test_partial_or_mixed(self):
        for pages in [
            [],
            [{"page": 1, "md": "a"}],
            [{"page": 2, "md": "b"}, {"page": 1, "md": "a"}],
            [{"page": 1, "md": "a"}, {"page": 2, "md": " "}],
        ]:
            with self.assertRaises(ValueError):
                check({"pages": pages}, [1, 2])

    def test_continue(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            db = connect(root)
            key = "f" * 64
            commit(db, key, "pdf", 2, [(1, "satu")], root)
            db.close()
            db = connect(root)
            self.assertEqual(db.execute("select done from documents").fetchone(), (1,))
            commit(db, key, "pdf", 2, [(2, "dua")], root)
            with self.assertRaises(sqlite3.IntegrityError):
                commit(db, key, "pdf", 2, [(2, "dua")], root)
            self.assertEqual(
                db.execute("select n from lookup where lookup match 'dua'").fetchone(),
                (2,),
            )
            self.assertEqual(db.execute("select done from documents").fetchone(), (2,))
            self.assertIn(
                "Halaman 2", (root / "markdown/pdf" / (key + ".md")).read_text()
            )
            db.close()

    def test_session(self):
        base = "http://127.0.0.1:3000"
        self.assertEqual(
            waha_path(base + "/api/files/default/a.jpg", base, "default"),
            base + "/api/files/default/a.jpg",
        )
        for url in (
            base + "/api/files/other/a.jpg",
            base + "/api/files/default/../a.jpg",
            base + "/api/files/default/a.jpg?key=abc",
            "https://invalid.local/api/files/default/a.jpg",
        ):
            with self.assertRaises(ValueError):
                waha_path(url, base, "default")


class SandboxReader(unittest.TestCase):
    def test_locked_fallback(self):
        from unittest.mock import patch
        from deploy import guidebooks as g

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.db"
            Path(str(path) + ".lock").touch()
            conn = sqlite3.connect(path)
            conn.executescript("""
             CREATE TABLE posts(source_key,external_id,current_hash);
             CREATE TABLE revisions(source_key,external_id,revision_hash,body,withdrawn,published_at);
             INSERT INTO posts VALUES('biro-jodoh-kkn-ugm','a','1'),('biro-jodoh-kkn-ugm','b','2');
             INSERT INTO revisions VALUES('biro-jodoh-kkn-ugm','a','1','public',0,1),('biro-jodoh-kkn-ugm','b','2','withdrawn',1,1);
            """)
            conn.close()
            original = sqlite3.connect

            def sandbox(url, **kw):
                if url.startswith(path.as_uri()):
                    raise sqlite3.OperationalError("unable to open database file")
                return original(url, **kw)

            with patch.object(g, "DB", path), patch.object(sqlite3, "connect", sandbox):
                self.assertEqual(g.current_rows(), [("a", "public")])
                Path(str(path) + "-wal").write_bytes(b"pending")
                with self.assertRaises(sqlite3.OperationalError):
                    g.current_rows()


class Rendering(unittest.TestCase):
    def test_fallback(self):
        import io, subprocess
        from unittest.mock import patch
        from deploy.vision_archive import render_page, g

        with patch.object(
            g,
            "sandbox",
            side_effect=[
                subprocess.CalledProcessError(-9, "pdftoppm"),
                b"\xff\xd8x\xff\xd9",
            ],
        ) as parser:
            self.assertEqual(render_page(io.BytesIO(b"x"), 7), b"\xff\xd8x\xff\xd9")
            self.assertEqual(parser.call_args.args[1], "pdftocairo")


class ExportRecovery(unittest.TestCase):
    def test_interrupted_replace(self):
        from unittest.mock import patch
        from deploy.vision_archive import sync_exports

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            db = connect(root)
            key = "a" * 64
            with patch.object(Path, "replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    commit(db, key, "pdf", 2, [(1, "test")], root)
            db.close()
            db = connect(root)
            sync_exports(db, root)
            self.assertEqual(
                db.execute("select count(*) from pending_export").fetchone()[0], 0
            )
            self.assertIn("test", (root / "markdown/pdf" / (key + ".md")).read_text())
            db.close()

class PortableRender(unittest.TestCase):
    def test_third_renderer(self):
        import io,subprocess
        from unittest.mock import patch
        from deploy.vision_archive import render_page,g
        failed=subprocess.CalledProcessError(1,"render")
        ok=b"\x89PNG\r\n\x1a\n...IEND\xaeB`\x82"
        with patch.object(g,"sandbox",side_effect=[failed,failed,ok]) as call:
            self.assertEqual(render_page(io.BytesIO(b"x"),3),ok)
            self.assertEqual(call.call_args.args[-2:],("/proc/self/fd/0","3"))
