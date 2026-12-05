import json
from pathlib import Path
import tempfile
import unittest

from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission
from cliplard.media_tasks import enqueue_transcribe
from cliplard.desktop_status import desktop_status
from cliplard.status import dashboard_status
from cliplard.transcription_workflow import configure


class DesktopStatusTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"

    def test_empty_and_legacy_contract(self):
        with database(self.data) as conn:
            status=desktop_status(conn,clock=lambda:20)
            self.assertEqual(status["schema_version"],1)
            self.assertEqual(status["campaigns"],[])
            self.assertEqual(status["clips"]["exported"],0)
            self.assertFalse(status["publishing_enabled"])
            self.assertEqual(dashboard_status(conn)["schema_version"],2)
            self.assertFalse(conn.in_transaction)

    def test_campaign_and_global_counts_without_private_fields(self):
        source=self.root/"private-source.mp4"
        source.write_bytes(b"fixture")
        with database(self.data) as conn:
            c=create_campaign(conn,"Alpha").id
            other=create_campaign(conn,"Beta").id
            set_paused(conn,c,False)
            register_candidate(conn,source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(c,str(source)))
            record_local_permission(conn,c,source,"secret evidence",now=10)
            conn.commit()
            enqueue_transcribe(conn,c,source,clock=lambda:11)
            configure(conn,c,enabled=True)
            report=desktop_status(conn,clock=lambda:20)
            self.assertEqual(report["campaign_count"],2)
            self.assertEqual(report["permission_records"],1)
            self.assertEqual(report["media_tasks"]["transcribe"]["queued"],1)
            alpha,beta=report["campaigns"]
            self.assertEqual(alpha["id"],c)
            self.assertTrue(alpha["stage_enabled"]["transcription"])
            self.assertEqual(alpha["media_tasks"]["transcribe"]["queued"],1)
            self.assertEqual(beta["id"],other)
            self.assertEqual(beta["media_tasks"]["transcribe"]["queued"],0)
            self.assertNotIn(str(source),json.dumps(report))
            self.assertNotIn("secret evidence",json.dumps(report))

    def test_bounded_campaign_payload(self):
        with database(self.data) as conn:
            for i in range(30):
                create_campaign(conn,f"{i:02d} "+("界"*95))
            conn.commit()
            report=desktop_status(conn,clock=lambda:20)
            self.assertEqual(report["campaign_count"],30)
            self.assertEqual(len(report["campaigns"]),25)
            self.assertLess(len(json.dumps(report).encode()),65536)

    def test_rejects_uncommitted_snapshot(self):
        with database(self.data) as conn:
            create_campaign(conn,"Uncommitted")
            with self.assertRaises(ValueError):
                desktop_status(conn)
