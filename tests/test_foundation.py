import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.discovery import discover_local
from cliplard.storage import database, register_candidate

class FoundationTests(unittest.TestCase):
    def test_discovery_filters_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.MP4").touch()
            (root / "notes.txt").touch()
            (root / "nested").mkdir()
            (root / "nested" / "b.mkv").touch()
            self.assertEqual({p.name for p in discover_local(root)}, {"a.MP4", "b.mkv"})

    def test_duplicate_registration_and_rights_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media = root / "a.mp4"
            media.write_bytes(b"first")
            with database(root / "data") as conn:
                register_candidate(conn, media)
                register_candidate(conn, media)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_videos").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT rights_status FROM source_videos").fetchone()[0], "unverified")
                conn.execute("UPDATE source_videos SET rights_status='approved'")
            media.write_bytes(b"changed content")
            with database(root / "data") as conn:
                register_candidate(conn, media)
                self.assertEqual(conn.execute("SELECT rights_status FROM source_videos").fetchone()[0], "unverified")

    def test_cli_persistence_and_publishing_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.mp4").touch()
            prefix = ["--data-dir", str(root / "data")]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(prefix + ["discover", str(root)]), 0)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(prefix + ["status"]), 0)
            result = json.loads(out.getvalue())
            self.assertEqual(result["source_videos"], 1)
            self.assertFalse(result["publishing_enabled"])

if __name__ == "__main__":
    unittest.main()
