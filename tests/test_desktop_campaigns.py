import json
from pathlib import Path
import tempfile
import unittest

from cliplard.storage import database
from cliplard.desktop_campaigns import campaign_detail,save_campaign
from cliplard.campaigns import set_paused,get_campaign
from cliplard.transcription_workflow import configure,policy


class DesktopCampaignTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name)/"db"

    def save(self,conn,**payload):
        return save_campaign(conn,json.dumps(payload))

    def create(self,conn):
        return self.save(conn,action="create",name="Example",topic="Local videos")

    def edit(self,conn,c,**changes):
        data={k:c[k] for k in ("id","revision","name","topic","automation_mode",
                               "daily_post_limit","discovery_interval_minutes")}
        data.update(changes)
        return self.save(conn,action="edit",**data)

    def test_create_manual_paused_and_persistent(self):
        with database(self.data) as conn:
            c=self.create(conn)
            self.assertTrue(c["paused"])
            self.assertEqual(c["automation_mode"],"manual")
            self.assertFalse(c["publishing_enabled"])
        with database(self.data) as conn:
            self.assertEqual(campaign_detail(conn,c["id"]),c)

    def test_mode_changes_pause_and_other_edits_preserve_state(self):
        with database(self.data) as conn:
            c=self.create(conn)
            set_paused(conn,c["id"],False)
            conn.commit()
            c=campaign_detail(conn,c["id"])
            renamed=self.edit(conn,c,name="Renamed")
            self.assertFalse(renamed["paused"])
            self.assertNotEqual(renamed["revision"],c["revision"])
            updated=self.edit(conn,renamed,automation_mode="semi_automatic",discovery_interval_minutes=15)
            self.assertTrue(updated["paused"])
            self.assertEqual(updated["discovery_interval_minutes"],15)

    def test_stale_edit_and_duplicate_rejected(self):
        with database(self.data) as conn:
            c=self.create(conn)
            self.edit(conn,c,name="New")
            with self.assertRaises(ValueError):
                self.edit(conn,c,topic="stale")
            with self.assertRaises(ValueError):
                self.save(conn,action="duplicate",id=c["id"],revision=c["revision"],name="Copy")
            self.assertEqual(get_campaign(conn,c["id"]).name,"New")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0],1)

    def test_duplicate_copies_preferences_not_workflow_policies(self):
        with database(self.data) as conn:
            c=self.create(conn)
            c=self.edit(conn,c,automation_mode="autonomous",daily_post_limit=3)
            configure(conn,c["id"],enabled=True)
            copy=self.save(conn,action="duplicate",id=c["id"],revision=c["revision"],name="Copy")
            self.assertNotEqual(copy["id"],c["id"])
            self.assertTrue(copy["paused"])
            self.assertEqual(copy["automation_mode"],"manual")
            self.assertEqual(copy["topic"],c["topic"])
            self.assertEqual(copy["daily_post_limit"],3)
            self.assertFalse(policy(conn,copy["id"])["enabled"])

    def test_invalid_requests_do_not_mutate(self):
        with database(self.data) as conn:
            c=self.create(conn)
            for payload in ('[]','{','{"action":"delete"}','{"action":"create","name":"x","topic":"","paused":false}',
                            json.dumps({"action":"create","name":"x"*101,"topic":""}),
                            json.dumps({"action":"create","name":"bad\\nname","topic":""})," "*8193):
                with self.assertRaises(ValueError):
                    save_campaign(conn,payload)
            for changes in ({"daily_post_limit":True},{"discovery_interval_minutes":4},{"automation_mode":"unknown"}):
                with self.assertRaises(ValueError):
                    self.edit(conn,c,**changes)
            self.assertEqual(campaign_detail(conn,c["id"]),c)
            self.assertFalse(conn.in_transaction)

    def test_cli_round_trip(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        def call(*args):
            out=StringIO()
            with redirect_stdout(out),redirect_stderr(StringIO()):
                result=main(["--data-dir",str(self.data),*args])
            self.assertEqual(result,0)
            return json.loads(out.getvalue())
        c=call("desktop-campaign-save",json.dumps({"action":"create","name":"--literal","topic":"Example"}))
        self.assertEqual(call("desktop-campaign-detail",c["id"]),c)
