"""Caption DDL and installed schema-43 tests on disposable populated databases.

These structural fixtures deliberately do not represent authorized revisions.
No private user database is used.
"""
import sqlite3
import unittest

from cliplard.migrations import migrate
from cliplard.advisory_caption_schema import DDL,MAX_REVISIONS_PER_DRAFT,MAX_REVISIONS_PER_LINEAGE
from cliplard.advisory_caption_revision import MAX_RECORD_BYTES


class AdvisoryCaptionSchemaTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA trusted_schema=OFF")
        migrate(self.conn)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],49)
        self.conn.execute("DROP TABLE local_write_recovery")
        self.conn.execute("DROP TABLE long_window_execution_observations")
        self.conn.execute("DROP TABLE advisory_caption_generation")
        self.conn.execute("DROP TABLE advisory_caption_revisions")
        self.conn.execute("DROP INDEX advisory_draft_campaign_identity")
        self.conn.execute("PRAGMA user_version=42")
        self.cid="a"*32
        self.other="b"*32
        self.run="c"*32
        self.lineage="3"*64
        self.draft="d"*64
        self.second_draft="e"*64
        for cid in (self.cid,self.other):
            self.conn.execute("INSERT INTO campaigns(id,name) VALUES (?,?)",(cid,"Fixture"))
        self.conn.execute("INSERT INTO source_videos(path,size_bytes,mtime_ns) VALUES ('fixture.mp4',1,1)")
        self.conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,"fixture.mp4"))
        self.conn.execute("INSERT INTO long_transcription_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.run,self.cid,"fixture.mp4","1"*64,"fixture","synthetic","2"*64,1,"cpu",603000,300000,0,10))
        parent={"lineage_sha256":self.lineage,"campaign_id":self.cid,"run_id":self.run,
            "journal_sha256":"4"*64,"review_sha256":"5"*64,"proposal_sha256":"6"*64,
            "attempt_evidence_sha256":"7"*64,"config_sha256":"2"*64,"permission_sha256":"1"*64,
            "clip_transcript_sha256":"8"*64,"simulated":1,"complete_evidence":0,
            "source_audio_ms":603000,"source_start_ms":600000,"source_end_ms":603000,
            "clip_audio_ms":3000,"segment_count":2,"word_count":2,"recorded_at":12}
        self.conn.execute("INSERT INTO advisory_clip_lineage ("+",".join(parent)+") VALUES ("+
            ",".join("?" for _ in parent)+")",tuple(parent.values()))
        for draft in (self.draft,self.second_draft):
            self.conn.execute("INSERT INTO advisory_edit_drafts VALUES (?,?,?,?,?)",
                (draft,self.cid,self.lineage,"{}",13))
        self.conn.commit()
        self.row={"record_sha256":"1"*64,"campaign_id":self.cid,"lineage_sha256":self.lineage,
            "draft_sha256":self.draft,"revision_sha256":"2"*64,"record_json":"{}","recorded_at":14}

    def stage(self):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            for statement in DDL:
                self.conn.execute(statement)

    def insert(self,**overrides):
        row={**self.row,**overrides}
        self.conn.execute("INSERT INTO advisory_caption_revisions ("+",".join(row)+") VALUES ("+
            ",".join("?" for _ in row)+")",tuple(row.values()))

    def test_isolated_staging_preserves_existing_schema_and_rows(self):
        before=self.conn.execute("SELECT * FROM advisory_edit_drafts ORDER BY draft_sha256").fetchall()
        self.assertIsNone(self.conn.execute("SELECT name FROM sqlite_schema WHERE name='advisory_caption_revisions'").fetchone())
        self.stage()
        self.insert()
        self.conn.commit()
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],42)
        self.assertEqual(self.conn.execute("SELECT * FROM advisory_edit_drafts ORDER BY draft_sha256").fetchall(),before)
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertEqual(self.conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])
        for table in ("transcripts","clip_candidates","caption_revisions","timeline_revisions"):
            self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)

    def test_installed_schema43_upgrade_and_idempotence(self):
        before=self.conn.execute("SELECT * FROM advisory_edit_drafts ORDER BY draft_sha256").fetchall()
        migrate(self.conn)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],49)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],0)
        self.insert()
        self.conn.commit()
        revisions=self.conn.execute("SELECT * FROM advisory_caption_revisions").fetchall()
        migrate(self.conn)
        self.assertEqual(self.conn.execute("SELECT * FROM advisory_caption_revisions").fetchall(),revisions)
        self.assertEqual(self.conn.execute("SELECT * FROM advisory_edit_drafts ORDER BY draft_sha256").fetchall(),before)
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertEqual(self.conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])

    def test_exact_parent_scope_duplicate_revision_and_retention(self):
        self.stage()
        self.insert()
        for overrides in ({},{"record_sha256":"0"*64},
                          {"record_sha256":"0"*64,"revision_sha256":"0"*64,"campaign_id":self.other},
                          {"record_sha256":"0"*64,"revision_sha256":"0"*64,"lineage_sha256":"0"*64},
                          {"record_sha256":"0"*64,"revision_sha256":"0"*64,"draft_sha256":"0"*64}):
            with self.subTest(overrides=overrides),self.assertRaises(sqlite3.IntegrityError):
                self.insert(**overrides)
        # A different parent may have the same structural revision digest.
        # Exact payload binding is separately enforced by the application.
        self.insert(record_sha256="0"*64,draft_sha256=self.second_draft)
        for sql in ("DELETE FROM advisory_edit_drafts",
                    "UPDATE advisory_edit_drafts SET draft_sha256='"+
                    "f"*64+"' WHERE draft_sha256='"+self.draft+"'",
                    "DELETE FROM advisory_clip_lineage"):
            with self.subTest(sql=sql),self.assertRaises(sqlite3.IntegrityError):
                self.conn.execute(sql)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],2)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_edit_drafts").fetchone()[0],2)

    def test_structural_fields_and_utf8_byte_ceiling(self):
        self.stage()
        for key in ("record_sha256","lineage_sha256","draft_sha256","revision_sha256"):
            for value in (None,"A"*64,b"a"*64,"a"*63,"a"*64+"\x00suffix"):
                with self.subTest(key=key,value=value),self.assertRaises(sqlite3.IntegrityError):
                    self.insert(**{key:value})
        for overrides in ({"campaign_id":"a"*31},{"record_json":None},{"record_json":b"{}"},
                          {"record_json":""},{"record_json":"{}\x00"},
                          {"record_json":"x"*(MAX_RECORD_BYTES+1)},
                          {"record_json":"é"*(MAX_RECORD_BYTES//2+1)},
                          {"recorded_at":-1},{"recorded_at":4102444801},{"recorded_at":14.5}):
            with self.subTest(overrides=overrides),self.assertRaises(sqlite3.IntegrityError):
                self.insert(**overrides)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],0)
        self.insert(record_json="é"*(MAX_RECORD_BYTES//2))
        self.assertEqual(self.conn.execute("SELECT length(CAST(record_json AS BLOB)) FROM advisory_caption_revisions").fetchone()[0],MAX_RECORD_BYTES)
        self.assertEqual((MAX_REVISIONS_PER_DRAFT,MAX_REVISIONS_PER_LINEAGE),(25,100))

    def test_history_index_and_deterministic_order(self):
        self.stage()
        self.insert()
        self.insert(record_sha256="0"*64,revision_sha256="0"*64)
        self.insert(record_sha256="f"*64,revision_sha256="f"*64,recorded_at=15,draft_sha256=self.second_draft)
        sql="SELECT record_sha256 FROM advisory_caption_revisions WHERE campaign_id=? AND lineage_sha256=? AND draft_sha256=? ORDER BY recorded_at DESC,record_sha256 DESC"
        args=(self.cid,self.lineage,self.draft)
        self.assertEqual(self.conn.execute(sql,args).fetchall(),[("1"*64,),("0"*64,)])
        plan=self.conn.execute("EXPLAIN QUERY PLAN "+sql,args).fetchall()
        self.assertTrue(any("advisory_caption_revision_history" in row[3] for row in plan))
        self.assertFalse(any("TEMP B-TREE" in row[3] for row in plan))

    def test_late_ddl_conflict_rolls_back_all_new_objects(self):
        self.conn.execute("CREATE TABLE fixture_conflict (value TEXT)")
        self.conn.execute("CREATE INDEX advisory_caption_revision_history ON fixture_conflict(value)")
        self.conn.execute("INSERT INTO fixture_conflict VALUES ('preserve')")
        self.conn.commit()
        before=self.conn.execute("SELECT * FROM advisory_edit_drafts").fetchall()
        with self.assertRaises(sqlite3.OperationalError):
            self.stage()
        for name in ("advisory_draft_campaign_identity","advisory_caption_revisions"):
            self.assertIsNone(self.conn.execute("SELECT name FROM sqlite_schema WHERE name=?",(name,)).fetchone())
        self.assertEqual(self.conn.execute("SELECT value FROM fixture_conflict").fetchall(),[("preserve",)])
        self.assertEqual(self.conn.execute("SELECT * FROM advisory_edit_drafts").fetchall(),before)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],42)
        self.assertFalse(self.conn.in_transaction)
