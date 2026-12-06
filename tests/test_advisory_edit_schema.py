"""Exercise schema-42 draft migration through the current schema and populated schema-41 upgrades in disposable SQLite databases."""
import sqlite3
import unittest

from cliplard.migrations import migrate,SCHEMA_VERSION
from cliplard.advisory_edit_recipe import encode,decode


class AdvisoryEditSchemaTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA trusted_schema=OFF")
        migrate(self.conn)
        self.assertEqual(SCHEMA_VERSION,49)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
        self.conn.execute("DROP TABLE local_write_recovery")
        self.conn.execute("DROP TABLE long_window_execution_observations")
        self.conn.execute("DROP TABLE advisory_caption_generation")
        self.conn.execute("DROP TABLE advisory_caption_revisions")
        self.conn.execute("DROP INDEX advisory_draft_campaign_identity")
        self.conn.execute("DROP TABLE advisory_edit_drafts")
        self.conn.execute("DROP INDEX advisory_lineage_campaign_identity")
        self.conn.execute("PRAGMA user_version=41")
        self.assertIsNone(self.conn.execute("SELECT name FROM sqlite_schema WHERE name='advisory_edit_drafts'").fetchone())
        self.cid="a"*32
        self.other="b"*32
        self.rid="c"*32
        self.lineage="3"*64
        for cid in (self.cid,self.other):
            self.conn.execute("INSERT INTO campaigns(id,name) VALUES (?,?)",(cid,"Fixture"))
        self.conn.execute("INSERT INTO source_videos(path,size_bytes,mtime_ns) VALUES ('fixture.mp4',1,1)")
        self.conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,"fixture.mp4"))
        self.conn.execute("INSERT INTO long_transcription_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.rid,self.cid,"fixture.mp4","1"*64,"fixture","synthetic","2"*64,1,"cpu",603000,300000,0,10))
        parent={"lineage_sha256":self.lineage,"campaign_id":self.cid,"run_id":self.rid,
            "journal_sha256":"4"*64,"review_sha256":"5"*64,"proposal_sha256":"6"*64,
            "attempt_evidence_sha256":"7"*64,"config_sha256":"2"*64,"permission_sha256":"1"*64,
            "clip_transcript_sha256":"8"*64,"simulated":1,"complete_evidence":0,
            "source_audio_ms":603000,"source_start_ms":600000,"source_end_ms":603000,
            "clip_audio_ms":3000,"segment_count":2,"word_count":2,"recorded_at":12}
        self.conn.execute("INSERT INTO advisory_clip_lineage ("+",".join(parent)+") VALUES ("+
            ",".join("?" for _ in parent)+")",tuple(parent.values()))
        self.conn.commit()
        self.recipe={"schema_version":1,"kind":"advisory-edit-recipe-v1",
            "campaign_id":self.cid,"run_id":self.rid,"review_sha256":"5"*64,"proposal_sha256":"6"*64,
            "lineage_sha256":self.lineage,"compatibility_sha256":"9"*64,
            "min_ms":1000,"target_ms":3000,"max_ms":4000,"limit":5,"source_audio_ms":603000,
            "proposal_source_start_ms":600000,"proposal_source_end_ms":603000,
            "trim_start_ms":1000,"trim_end_ms":3000,"mode":"words"}
        raw,digest=encode(self.recipe)
        self.row={"draft_sha256":digest,"campaign_id":self.cid,"lineage_sha256":self.lineage,
                  "recipe_json":raw,"recorded_at":13}

    def install(self):
        migrate(self.conn)

    def insert(self,**overrides):
        row={**self.row,**overrides}
        self.conn.execute("INSERT INTO advisory_edit_drafts ("+",".join(row)+") VALUES ("+
            ",".join("?" for _ in row)+")",tuple(row.values()))

    def test_isolated_schema_and_recipe_roundtrip(self):
        before=self.conn.execute("SELECT * FROM advisory_clip_lineage").fetchall()
        self.install()
        self.insert()
        raw,digest=self.conn.execute("SELECT recipe_json,draft_sha256 FROM advisory_edit_drafts").fetchone()
        self.assertEqual(decode(raw,digest),self.recipe)
        self.assertEqual(self.conn.execute("SELECT * FROM advisory_clip_lineage").fetchall(),before)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
        self.conn.commit()
        migrate(self.conn)
        self.assertEqual(self.conn.execute("SELECT recipe_json,draft_sha256 FROM advisory_edit_drafts").fetchall(),[(raw,digest)])
        for table in ("transcripts","clip_candidates","caption_revisions","timeline_revisions"):
            self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertEqual(self.conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])

    def test_duplicate_missing_parent_and_cross_campaign_rejected(self):
        self.install()
        self.insert()
        for overrides in ({},{"draft_sha256":"0"*64,"campaign_id":self.other},
                          {"draft_sha256":"0"*64,"lineage_sha256":"0"*64}):
            with self.subTest(overrides=overrides),self.assertRaises(sqlite3.IntegrityError):
                self.insert(**overrides)
        for sql in ("DELETE FROM advisory_clip_lineage",
                    "UPDATE advisory_clip_lineage SET lineage_sha256='"+("0"*64)+"'"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.conn.execute(sql)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_edit_drafts").fetchone()[0],1)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_clip_lineage").fetchone()[0],1)

    def test_invalid_structural_fields_rejected(self):
        self.install()
        for overrides in ({"draft_sha256":None},{"draft_sha256":"A"*64},{"draft_sha256":b"0"*64},
                          {"draft_sha256":"0"*64+"\x00suffix"},{"campaign_id":"a"*31},
                          {"lineage_sha256":"z"*64},{"recipe_json":None},{"recipe_json":b"{}"},
                          {"recipe_json":""},{"recipe_json":"x"*4097},{"recipe_json":"é"*2049},
                          {"recipe_json":"{}\x00"},{"recorded_at":-1},{"recorded_at":4102444801},
                          {"recorded_at":12.5}):
            with self.subTest(overrides=overrides),self.assertRaises(sqlite3.IntegrityError):
                self.insert(**overrides)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_edit_drafts").fetchone()[0],0)

    def test_history_index_and_deterministic_order(self):
        self.install()
        self.insert()
        second={**self.recipe,"mode":"segments","compatibility_sha256":"a"*64}
        raw,digest=encode(second)
        self.insert(draft_sha256=digest,recipe_json=raw)
        actual=self.conn.execute("SELECT draft_sha256 FROM advisory_edit_drafts WHERE campaign_id=? AND lineage_sha256=? "
            "ORDER BY recorded_at DESC,draft_sha256 DESC",(self.cid,self.lineage)).fetchall()
        self.assertEqual(actual,[(key,) for key in sorted((digest,self.row["draft_sha256"]),reverse=True)])
        plan=self.conn.execute("EXPLAIN QUERY PLAN SELECT draft_sha256 FROM advisory_edit_drafts "
            "WHERE campaign_id=? AND lineage_sha256=? ORDER BY recorded_at DESC,draft_sha256 DESC",
            (self.cid,self.lineage)).fetchall()
        self.assertTrue(any("advisory_edit_draft_history" in row[3] for row in plan))

    def test_partial_ddl_failure_rolls_back_parent_index(self):
        self.conn.execute("CREATE TABLE advisory_edit_drafts (fixture TEXT)")
        self.conn.execute("INSERT INTO advisory_edit_drafts VALUES ('preserve')")
        self.conn.commit()
        with self.assertRaises(sqlite3.OperationalError):
            self.install()
        self.assertIsNone(self.conn.execute("SELECT name FROM sqlite_schema WHERE name='advisory_lineage_campaign_identity'").fetchone())
        self.assertEqual(self.conn.execute("SELECT fixture FROM advisory_edit_drafts").fetchall(),[("preserve",)])
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],41)
        self.assertFalse(self.conn.in_transaction)
