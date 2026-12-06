import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused,update_campaign
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.mock_accounts import change
from cliplard.publication_drafts import create,preview,list_drafts
from cliplard.mock_publication_schedule import reserve,calendar


class PublicationScheduleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.output=self.root/"export.mp4"
        self.output.write_bytes(b"export bytes")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Library").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)
        with database(self.data) as conn:
            self.clip=self.export(conn,self.output,"exported")

    def export(self,conn,path,state):
        row=_row(conn,self.cid,self.candidate)
        payload=b"export bytes"
        identifier=record_prepared(conn,row,path,hashlib.sha256(payload).hexdigest(),len(payload),
                                   MediaInfo(4,320,180,25,True),now=15)
        if state!="prepared":
            mark_export(conn,identifier,state)
        conn.commit()
        return identifier


    def account(self,conn,platform="youtube"):
        a=change(conn,json.dumps({"action":"create","platform":platform,"confirmed":True}),clock=lambda:16)
        return change(conn,json.dumps({"action":"authorize","id":a["id"],"revision":a["revision"],"confirmed":True}),clock=lambda:17)

    def request(self,account,**overrides):
        return json.dumps({"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
                           "metadata":{"title":"Example clip","description":"Offline fixture"},
                           "confirmed":True,**overrides})

    def draft(self,conn):
        return create(conn,self.request(self.account(conn)),clock=self.clock)


    def slot(self,conn,draft,stamp,**overrides):
        data={"campaign_id":self.cid,"draft_id":draft["id"],"scheduled_at":stamp,
              "timezone":"UTC","spacing_seconds":300,"confirmed":True,**overrides}
        return reserve(conn,json.dumps(data),clock=self.clock)

    def test_persistence_and_elapsed_never_published(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            slot=self.slot(conn,draft,600)
            self.assertFalse(slot["published"])
        with database(self.data) as conn:
            report=calendar(conn,self.cid,clock=lambda:599)
            self.assertEqual(report["items"][0]["status"],"reserved")
            self.assertEqual(calendar(conn,self.cid,clock=lambda:600)["items"][0]["status"],"elapsed_unexecuted")
            self.assertFalse(calendar(conn,self.cid,clock=lambda:1000)["items"][0]["published"])

    def test_daily_cap_and_next_day(self):
        with database(self.data) as conn:
            first=self.draft(conn)
            second=self.draft(conn)
            self.slot(conn,first,600)
            with self.assertRaisesRegex(ValueError,"daily slot"):
                self.slot(conn,second,1200)
            self.slot(conn,second,86400)
            self.assertEqual(len(calendar(conn,self.cid)["items"]),2)

    def test_spacing_on_both_sides_and_midnight(self):
        with database(self.data) as conn:
            update_campaign(conn,self.cid,daily_post_limit=4)
            conn.commit()
            first,second,third=(self.draft(conn) for _ in range(3))
            self.slot(conn,first,86400)
            for stamp in (86200,86600):
                with self.assertRaisesRegex(ValueError,"spacing"):
                    self.slot(conn,second,stamp)
            self.slot(conn,second,86100)
            self.slot(conn,third,86700)

    def test_duplicate_and_policy_pinning(self):
        with database(self.data) as conn:
            first,second=(self.draft(conn) for _ in range(2))
            self.slot(conn,first,600)
            with self.assertRaisesRegex(ValueError,"already reserved"):
                self.slot(conn,first,86400)
            with self.assertRaisesRegex(ValueError,"differs"):
                self.slot(conn,second,86400,spacing_seconds=60)
            with self.assertRaises(ValueError):
                self.slot(conn,second,86400,timezone="not/a/zone")

    def test_invalid_and_unconfirmed_requests(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            for stamp,extra in ((19,{}),(20+31*86400,{}),(True,{}),(600,{"confirmed":False}),
                                (600,{"spacing_seconds":59}),(600,{"campaign_id":"bad"})):
                with self.subTest(stamp=stamp,extra=extra),self.assertRaises(ValueError):
                    self.slot(conn,draft,stamp,**extra)
            self.assertEqual(calendar(conn,self.cid)["items"],[])

    def test_revoked_permission_and_changed_output(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.slot(conn,draft,600)
            self.output.write_bytes(b"export bytes")
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.slot(conn,draft,600)

    def test_timezone_local_day_and_dst(self):
        try:
            ZoneInfo("America/New_York")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA timezone data unavailable")
        with database(self.data) as conn:
            first,second=(self.draft(conn) for _ in range(2))
            # 1970-01-01 23:00 UTC and 1970-01-02 04:00 UTC
            # both fall on Jan 1 in New York.
            self.slot(conn,first,82800,timezone="America/New_York")
            with self.assertRaisesRegex(ValueError,"daily slot"):
                self.slot(conn,second,100800,timezone="America/New_York")
            slot=self.slot(conn,second,104400,timezone="America/New_York")
            self.assertTrue(slot["local_time"].startswith("1970-01-02T00:00:00"))

    def test_schema32_upgrade(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE translation_revisions")
            conn.execute("DROP TABLE metadata_revisions")
            conn.execute("DROP TABLE mock_publication_attempts")
            conn.execute("DROP TABLE mock_publication_slots")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=32")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(calendar(conn,self.cid)["items"],[])
