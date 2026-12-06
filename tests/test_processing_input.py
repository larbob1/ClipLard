import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.campaigns import create_campaign, set_paused
from cliplard.eligibility import record_local_permission, revoke_local_permission
from cliplard.processing_input import verified_input, _verified_input_observed
from cliplard.storage import database, register_candidate


class ProcessingInputTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "db"
        self.media = self.root / "fixture.mp4"
        self.media.write_bytes(b"synthetic fixture")
        with database(self.data) as conn:
            self.campaign = create_campaign(conn,"Test").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.media)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.media)))

    def approve(self, expires_at=None):
        with database(self.data) as conn:
            record_local_permission(conn,self.campaign,self.media,"Synthetic fixture reference",
                                    now=10,expires_at=expires_at)

    def test_snapshot_matches_and_is_cleaned(self):
        self.approve()
        with database(self.data) as conn:
            with verified_input(conn,self.campaign,self.media,clock=lambda:11) as snapshot:
                self.assertNotEqual(snapshot,self.media)
                self.assertEqual(snapshot,snapshot.resolve(strict=True))
                self.assertEqual(snapshot.read_bytes(),self.media.read_bytes())
            self.assertFalse(snapshot.exists())
            self.assertTrue(self.media.exists())

    def test_unverified_revoked_and_paused_inputs_are_blocked(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError), verified_input(conn,self.campaign,self.media,clock=lambda:11):
                self.fail("Unverified input")
        self.approve()
        with database(self.data) as conn:
            revoke_local_permission(conn,self.campaign,self.media)
        with database(self.data) as conn:
            with self.assertRaises(ValueError), verified_input(conn,self.campaign,self.media,clock=lambda:11):
                self.fail("Revoked input")
        self.approve()
        with database(self.data) as conn:
            set_paused(conn,self.campaign,True)
        with database(self.data) as conn:
            with self.assertRaises(ValueError), verified_input(conn,self.campaign,self.media,clock=lambda:11):
                self.fail("Paused campaign")

    def test_size_limit_and_expiry(self):
        self.approve(expires_at=20)
        with database(self.data) as conn:
            with self.assertRaises(ValueError), verified_input(conn,self.campaign,self.media,max_bytes=1,clock=lambda:11):
                self.fail("Oversized input")
            with self.assertRaises(ValueError), verified_input(conn,self.campaign,self.media,clock=lambda:20):
                self.fail("Expired input")

    def test_expiration_during_copy(self):
        self.approve(expires_at=20)
        times = iter((11,20))
        with database(self.data) as conn:
            with self.assertRaises(ValueError), verified_input(conn,self.campaign,self.media,clock=lambda:next(times)):
                self.fail("Expired during preparation")

    def test_copy_digest_mismatch(self):
        self.approve()
        with database(self.data) as conn:
            def changed(*args, **kwargs):
                self.media.write_bytes(b"changed bytes")
                return "eligible"
            with patch("cliplard.processing_input.local_processing_eligibility",side_effect=changed):
                with self.assertRaises(ValueError), verified_input(conn,self.campaign,self.media,clock=lambda:11):
                    self.fail("Changed bytes")

    def test_cleanup_on_consumer_exception(self):
        self.approve()
        with database(self.data) as conn:
            with self.assertRaises(RuntimeError):
                with verified_input(conn,self.campaign,self.media,clock=lambda:11) as snapshot:
                    raise RuntimeError("Synthetic consumer failure")
            self.assertFalse(snapshot.exists())

    def test_permission_cli_requires_review_and_can_revoke(self):
        prefix = ["--data-dir",str(self.data)]
        record = ["permission-record",self.campaign,str(self.media),"--evidence","Synthetic fixture"]
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(prefix+record)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+record+["--confirm-reviewed"]),0)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+["permission-check",self.campaign,str(self.media)]),0)
            self.assertEqual(json.loads(out.getvalue())["eligibility"],"eligible")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+["permission-revoke",self.campaign,str(self.media)]),0)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix+["permission-check",self.campaign,str(self.media)]),0)
            self.assertEqual(json.loads(out.getvalue())["eligibility"],"revoked")

    def test_size_limit_precedes_eligibility_hash_and_copy(self):
        self.approve()
        with database(self.data) as conn:
            with patch("cliplard.processing_input.local_processing_eligibility") as check, \
                 patch("cliplard.processing_input.tempfile.TemporaryDirectory") as temp:
                with self.assertRaisesRegex(ValueError,"Media exceeds input size limit"):
                    with verified_input(conn,self.campaign,self.media,max_bytes=1,clock=lambda:11):
                        self.fail("Oversized input")
                check.assert_not_called()
                temp.assert_not_called()

    def test_copy_rejects_growth_after_size_snapshot(self):
        self.approve()
        original=Path.open
        with database(self.data) as conn:
            def open_path(path,*args,**kwargs):
                if path==self.media and args==("rb",):
                    with original(path,"ab") as out:
                        out.write(b"extra")
                return original(path,*args,**kwargs)
            with patch("cliplard.processing_input.local_processing_eligibility",return_value="eligible"), \
                 patch("cliplard.processing_input.Path.open",new=open_path):
                with self.assertRaisesRegex(ValueError,"Media exceeds input size limit"):
                    with verified_input(conn,self.campaign,self.media,clock=lambda:11):
                        self.fail("Growing input")

    def test_observed_snapshot_identity_comes_from_actual_copy(self):
        self.approve()
        with database(self.data) as conn:
            with _verified_input_observed(conn,self.campaign,self.media,clock=lambda:11) as (snapshot,identity):
                from cliplard.eligibility import _fingerprint
                data=snapshot.read_bytes()
                self.assertEqual(snapshot,snapshot.resolve(strict=True))
                self.assertEqual(_fingerprint(snapshot)[:2],(hashlib.sha256(data).hexdigest(),len(data)))
                self.assertEqual(identity,{"source_sha256":hashlib.sha256(data).hexdigest(),
                                           "source_size_bytes":len(data)})
                self.assertEqual(data,self.media.read_bytes())
                self.assertNotEqual(snapshot,self.media)
            self.assertFalse(snapshot.exists())

    def test_observed_snapshot_rejects_changed_permission_without_yield(self):
        self.approve(expires_at=20)
        times=iter((11,20))
        with database(self.data) as conn:
            with self.assertRaises(ValueError), _verified_input_observed(
                    conn,self.campaign,self.media,clock=lambda:next(times)):
                self.fail("Observation escaped expired permission")
