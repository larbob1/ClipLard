import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.storage import database
from cliplard.campaigns import create_campaign,set_paused
from cliplard.desktop_discovery import save_folder,folder_detail
from cliplard.bounded_discovery import bounded_scan,scan_history
from cliplard.resources import Resources,GIB


class BoundedDiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.folder=root/"media"
        self.folder.mkdir()
        self.good=Resources(30*GIB,8*GIB,10)
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.cid,False)
            conn.commit()
            source=save_folder(conn,json.dumps({"action":"add","campaign_id":self.cid,"confirmed":True,
                "folder":str(self.folder),"include":["interview"],"exclude":["draft"]}))
            self.source=save_folder(conn,json.dumps({"action":"state","campaign_id":self.cid,"confirmed":True,
                "id":source["id"],"revision":source["revision"],"enabled":True}))

    def scan(self,conn,**kwargs):
        options={"confirmed":True,"clock":lambda:100,"monotonic":lambda:0,**kwargs}
        sample=options.pop("sample",self.good)
        return bounded_scan(conn,self.cid,self.source["id"],self.source["revision"],sample,**options)

    def test_metadata_only_scan_and_history(self):
        (self.folder/"Interview.mp4").write_bytes(b"fixture")
        (self.folder/"Interview draft.mp4").touch()
        (self.folder/"other.txt").touch()
        with database(self.data) as conn:
            result=self.scan(conn)
            self.assertEqual(result["run"]["matched"],1)
            self.assertEqual(result["run"]["outcome"],"completed")
            self.assertEqual(scan_history(conn,self.cid,self.source["id"])["runs"],[result["run"]])
            self.assertEqual(conn.execute("SELECT rights_status FROM source_videos").fetchone()[0],"unverified")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM local_permissions").fetchone()[0],0)
            self.scan(conn)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0],1)

    def test_entry_budget_counts_nonmedia_and_rolls_back(self):
        for i in range(5):
            (self.folder/f"interview-{i}.mp4").touch()
        with database(self.data) as conn:
            self.scan(conn)
            before=conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0]
            (self.folder/"not-video.txt").touch()
            (self.folder/"interview-new.mp4").touch()
            result=self.scan(conn,entry_limit=2)
            self.assertEqual(result["reasons"],["scan_budget_exceeded"])
            self.assertEqual(result["run"]["matched"],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0],before)
            self.assertEqual(len(scan_history(conn,self.cid,self.source["id"])["runs"]),2)

    def test_time_budget(self):
        (self.folder/"interview.mp4").touch()
        times=iter((0,0,6))
        with database(self.data) as conn:
            result=self.scan(conn,monotonic=lambda:next(times))
            self.assertEqual(result["run"]["outcome"],"failed")
            self.assertEqual(result["reasons"],["scan_budget_exceeded"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0],0)

    def test_resource_deferral_and_no_history(self):
        with database(self.data) as conn:
            result=self.scan(conn,sample=Resources())
            self.assertTrue(result["deferred"])
            self.assertIsNone(result["run"])
            self.assertEqual(scan_history(conn,self.cid,self.source["id"])["runs"],[])

    def test_confirmation_scope_and_pause(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.scan(conn,confirmed=False)
            with self.assertRaises(ValueError):
                scan_history(conn,self.other,self.source["id"])
            with self.assertRaises(ValueError):
                bounded_scan(conn,self.cid,self.source["id"],"stale",self.good,confirmed=True)
            set_paused(conn,self.cid,True)
            conn.commit()
            with self.assertRaises(ValueError):
                self.scan(conn)
            self.assertEqual(scan_history(conn,self.cid,self.source["id"])["runs"],[])

    def test_active_discovery_job_blocks_scan(self):
        with database(self.data) as conn:
            conn.execute("""INSERT INTO jobs(id,source_id,state,priority,created_at,available_at,max_attempts)
                VALUES ('job',?,'queued',50,1,1,3)""",(self.source["id"],))
            conn.commit()
            with self.assertRaises(ValueError):
                self.scan(conn)

    def test_io_failure_rollback_and_history(self):
        (self.folder/"interview.mp4").touch()
        with database(self.data) as conn:
            with patch("cliplard.bounded_discovery.register_candidate",side_effect=OSError("private")):
                result=self.scan(conn)
            self.assertEqual(result["reasons"],["scan_io_failed"])
            self.assertEqual(result["run"]["outcome"],"failed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_videos").fetchone()[0],0)
            self.assertEqual(scan_history(conn,self.cid,self.source["id"])["runs"],[result["run"]])
