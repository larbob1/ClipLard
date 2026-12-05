import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.mock_accounts import change
from cliplard.publication_drafts import create
from cliplard.mock_publication_schedule import reserve
from cliplard.mock_publication_attempts import status,begin,reconcile
from cliplard.offline_adapters import CONTRACTS,capabilities,normalize,reconcile_fixture,manual_review_manifest


class AdapterTests(unittest.TestCase):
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


    def reserved(self,conn):
        d=self.draft(conn)
        self.slot(conn,d,600)
        return d["id"]

    def start(self,conn,did,n=0,now=600,confirmed=True):
        return begin(conn,self.cid,did,expected_attempt=n,confirmed=confirmed,clock=lambda:now)

    def observe(self,conn,did,outcome,n=1,expected="pending",now=610,cooldown=None):
        return reconcile(conn,self.cid,did,attempt=n,expected_state=expected,outcome=outcome,
                         cooldown_seconds=cooldown,confirmed=True,clock=lambda:now)


    def envelope(self,platform,code,**extra):
        c=CONTRACTS[platform]
        return json.dumps({"fixture_version":c.fixture_version,"simulated":True,c.outcome_field:code,**extra})

    def test_all_five_fixture_contracts(self):
        self.assertEqual(len(capabilities()["adapters"]),5)
        for platform in CONTRACTS:
            with self.subTest(platform=platform):
                result=normalize(platform,self.envelope(platform,"fixture_accepted"))
                self.assertEqual(result["outcome"],"accepted")
                self.assertFalse(result["published"])
                self.assertFalse(result["publishing_enabled"])

    def test_fixture_outcome_mapping(self):
        for code,outcome in (("fixture_uncertain","ambiguous"),("fixture_rejected","rejected"),
                             ("fixture_missing","not_found"),("fixture_throttled","rate_limited")):
            extra={"cooldown_seconds":60} if outcome in ("not_found","rate_limited") else {}
            result=normalize("youtube",self.envelope("youtube",code,**extra))
            self.assertEqual(result["outcome"],outcome)
            self.assertEqual(result["cooldown_seconds"],extra.get("cooldown_seconds"))

    def test_reject_untrusted_envelopes(self):
        for payload in (self.envelope("facebook","fixture_accepted"),
                        self.envelope("youtube","fixture_accepted",token="secret"),
                        self.envelope("youtube","fixture_accepted",cooldown_seconds=60),
                        self.envelope("youtube","fixture_throttled",cooldown_seconds=True),
                        self.envelope("youtube","fixture_missing"),
                        self.envelope("youtube","unknown"),
                        self.envelope("youtube","fixture_accepted",simulated=False),
                        "[]" ,"x"*2049):
            with self.subTest(payload=payload[:100]),self.assertRaises(ValueError):
                normalize("youtube",payload)

    def test_stored_platform_bound_reconciliation(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
            def apply(platform,code,**extra):
                return reconcile_fixture(conn,self.cid,did,attempt=1,expected_state="pending",
                    payload=self.envelope(platform,code,**extra),confirmed=True,clock=lambda:610)
            with self.assertRaises(ValueError):
                apply("instagram","fixture_accepted")
            result=apply("youtube","fixture_throttled",cooldown_seconds=120)
            self.assertEqual(result["state"],"rate_limited")
            self.assertEqual(result["attempts"][0]["retry_at"],730)

    def test_review_manifest_no_overwrite_or_paths(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            target=self.root/"review.json"
            result=manual_review_manifest(conn,self.cid,draft["id"],target,confirmed=True,clock=self.clock)
            self.assertTrue(result["manifest_created"])
            raw=target.read_bytes()
            report=json.loads(raw)
            self.assertEqual(report["kind"],"local_review_only")
            self.assertFalse(report["publication_permission_verified"])
            self.assertNotIn(str(self.root),raw.decode())
            with self.assertRaises(FileExistsError):
                manual_review_manifest(conn,self.cid,draft["id"],target,confirmed=True,clock=self.clock)
            self.assertEqual(target.read_bytes(),raw)

    def test_review_manifest_requires_eligibility(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            target=self.root/"review.json"
            with self.assertRaises(ValueError):
                manual_review_manifest(conn,self.cid,draft["id"],target,clock=self.clock)
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                manual_review_manifest(conn,self.cid,draft["id"],target,confirmed=True,clock=self.clock)
            self.assertFalse(target.exists())

    def test_fixture_cannot_reconcile_unstarted_or_terminal_attempt(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            def apply():
                return reconcile_fixture(conn,self.cid,did,attempt=1,expected_state="pending",
                    payload=self.envelope("youtube","fixture_accepted"),confirmed=True,clock=lambda:610)
            with self.assertRaises(ValueError):
                apply()
            self.start(conn,did)
            self.assertEqual(apply()["state"],"accepted")
            with self.assertRaises(ValueError):
                apply()
