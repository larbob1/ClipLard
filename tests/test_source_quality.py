import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign
from cliplard.eligibility import record_local_permission
from cliplard.source_quality import source_audit
from cliplard.storage import database,register_candidate


class SourceQualityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        with database(self.data) as conn:
            self.a=create_campaign(conn,"Alpha").id
            self.b=create_campaign(conn,"Beta").id

    def add(self,conn,name,content=b"sample",cid=None,permission=False):
        cid=cid or self.a
        path=self.root/name
        path.write_bytes(content)
        register_candidate(conn,path)
        conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(cid,str(path)))
        if permission:
            record_local_permission(conn,cid,path,"private evidence",now=1)
        return path

    def test_file_states_and_no_mutation(self):
        with database(self.data) as conn:
            self.add(conn,"same.mp4")
            changed=self.add(conn,"changed.mp4")
            missing=self.add(conn,"missing.mp4")
            directory=self.add(conn,"folder.mp4")
            conn.commit()
            changed.write_bytes(b"changed longer")
            missing.unlink()
            directory.unlink()
            directory.mkdir()
            before=conn.execute("SELECT * FROM source_videos ORDER BY path").fetchall()
            result=source_audit(conn,self.a)
            states={i["filename"]:i["file_state"] for i in result["items"]}
            self.assertEqual(states,{"same.mp4":"unchanged_metadata","changed.mp4":"changed_metadata",
                "missing.mp4":"missing","folder.mp4":"unavailable"})
            self.assertEqual(result["changed_records"],0)
            self.assertEqual(result["deleted"],0)
            self.assertEqual(conn.execute("SELECT * FROM source_videos ORDER BY path").fetchall(),before)

    def test_recorded_duplicate_groups_campaign_scoped(self):
        with database(self.data) as conn:
            self.add(conn,"one.mp4",permission=True)
            changed=self.add(conn,"two.mp4",permission=True)
            self.add(conn,"three.mp4",cid=self.b,permission=True)
            self.add(conn,"unverified.mp4")
            conn.commit()
            changed.write_bytes(b"different bytes")
            result=source_audit(conn,self.a)
            rows={i["filename"]:i for i in result["items"]}
            self.assertEqual(rows["one.mp4"]["recorded_group_count"],2)
            self.assertEqual(rows["one.mp4"]["recorded_duplicate_group"],rows["two.mp4"]["recorded_duplicate_group"])
            self.assertEqual(rows["two.mp4"]["file_state"],"changed_metadata")
            self.assertIsNone(rows["unverified.mp4"]["recorded_duplicate_group"])
            self.assertIsNone(source_audit(conn,self.b)["items"][0]["recorded_duplicate_group"])
            self.assertNotIn(hashlib.sha256(b"sample").hexdigest(),json.dumps(result))
            self.assertNotIn("private evidence",json.dumps(result))

    def test_pagination_sort_and_exact_scope(self):
        with database(self.data) as conn:
            for i in range(30):
                self.add(conn,f"source-{i:02}.mp4",b"x"*(i+1))
            self.add(conn,"other.mp4",cid=self.b)
            conn.commit()
            first=source_audit(conn,self.a,sort="size")
            second=source_audit(conn,self.a,page=99,sort="size")
            self.assertEqual(first["total"],30)
            self.assertEqual(first["items"][0]["size_bytes"],30)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual(second["page"],1)
            self.assertEqual(len(second["items"]),5)
            self.assertFalse({i["id"] for i in first["items"]}&{i["id"] for i in second["items"]})
            self.assertEqual(source_audit(conn,self.a,search="source-01")["total"],1)

    def test_deadline_skips_unchecked_entries(self):
        with database(self.data) as conn:
            self.add(conn,"one.mp4")
            self.add(conn,"two.mp4")
            conn.commit()
            ticks=iter((0,0,6))
            result=source_audit(conn,self.a,monotonic=lambda:next(ticks))
            self.assertEqual(result["counts"]["not_checked"],1)
            self.assertEqual(result["counts"]["unchanged_metadata"],1)

    def test_invalid_requests(self):
        with database(self.data) as conn:
            for kw in ({"sort":"path; DELETE"},{"page":True},{"search":"x"*101}):
                with self.assertRaises(ValueError):
                    source_audit(conn,self.a,**kw)
            with self.assertRaises(ValueError):
                source_audit(conn,"0"*32)

    def test_cli_roundtrip(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with database(self.data) as conn:
            self.add(conn,"video.mp4")
        out=StringIO()
        with redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(["--data-dir",str(self.data),"desktop-library-audit",self.a,"--sort","size"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())["counts"]["unchanged_metadata"],1)
