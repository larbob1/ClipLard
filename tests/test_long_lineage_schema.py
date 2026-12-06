"""Exercise installed schema-41 lineage constraints in disposable memory."""
import sqlite3
import unittest

from cliplard.migrations import migrate, SCHEMA_VERSION


class LongLineageSchemaTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA foreign_keys=ON")
        migrate(self.conn)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
        self.assertEqual(SCHEMA_VERSION,49)
        self.assertEqual(self.conn.execute("SELECT name FROM sqlite_schema WHERE name='advisory_clip_lineage'").fetchone(),
                         ("advisory_clip_lineage",))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_clip_lineage").fetchone()[0],0)
        self.cid="a"*32
        self.other="b"*32
        self.rid="c"*32
        for cid in (self.cid,self.other):
            self.conn.execute("INSERT INTO campaigns(id,name) VALUES (?,?)",(cid,"Fixture"))
        self.conn.execute("INSERT INTO source_videos(path,size_bytes,mtime_ns) VALUES ('fixture.mp4',1,1)")
        self.conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,"fixture.mp4"))
        self.conn.execute("INSERT INTO long_transcription_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.rid,self.cid,"fixture.mp4","1"*64,"fixture","synthetic","2"*64,1,"cpu",601000,300000,0,10))
        self.conn.commit()
        self.row={"lineage_sha256":"3"*64,"campaign_id":self.cid,"run_id":self.rid,
            "journal_sha256":"4"*64,"review_sha256":"5"*64,"proposal_sha256":"6"*64,
            "attempt_evidence_sha256":"7"*64,"config_sha256":"2"*64,"permission_sha256":"1"*64,
            "clip_transcript_sha256":"8"*64,"simulated":1,"complete_evidence":0,
            "source_audio_ms":601000,"source_start_ms":600000,"source_end_ms":601000,
            "clip_audio_ms":1000,"segment_count":1,"word_count":1,"recorded_at":12}

    def insert(self,**overrides):
        row={**self.row,**overrides}
        self.conn.execute("INSERT INTO advisory_clip_lineage ("+",".join(row)+") VALUES ("+
            ",".join("?" for _ in row)+")",tuple(row.values()))

    def test_source_origin_and_isolation(self):
        self.insert()
        self.assertEqual(self.conn.execute("SELECT source_start_ms,source_end_ms,clip_audio_ms FROM advisory_clip_lineage").fetchone(),
            (600000,601000,1000))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertEqual(self.conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])

    def test_schema40_upgrade_preserves_existing_run_and_window(self):
        # Simulate an installed schema-40 prefix with existing journal metadata.
        self.conn.execute("DROP TABLE local_write_recovery")
        self.conn.execute("DROP TABLE long_window_execution_observations")
        self.conn.execute("DROP TABLE advisory_caption_generation")
        self.conn.execute("DROP TABLE advisory_caption_revisions")
        self.conn.execute("DROP INDEX advisory_draft_campaign_identity")
        self.conn.execute("DROP TABLE advisory_edit_drafts")
        self.conn.execute("DROP TABLE advisory_clip_lineage")
        self.conn.execute("DROP INDEX long_run_campaign_identity")
        self.conn.execute("PRAGMA user_version=40")
        self.conn.execute("INSERT INTO long_transcription_windows(run_id,window_index,state) VALUES (?,0,'queued')",
                          (self.rid,))
        self.conn.commit()
        run_before=self.conn.execute("SELECT * FROM long_transcription_runs").fetchall()
        window_before=self.conn.execute("SELECT * FROM long_transcription_windows").fetchall()
        migrate(self.conn)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
        self.assertEqual(self.conn.execute("SELECT * FROM long_transcription_runs").fetchall(),run_before)
        self.assertEqual(self.conn.execute("SELECT * FROM long_transcription_windows").fetchall(),window_before)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_clip_lineage").fetchone()[0],0)
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertEqual(self.conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])
        migrate(self.conn)
        self.assertEqual(self.conn.execute("SELECT * FROM long_transcription_runs").fetchall(),run_before)
        self.assertEqual(self.conn.execute("SELECT * FROM long_transcription_windows").fetchall(),window_before)
        self.insert()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_clip_lineage").fetchone()[0],1)

    def test_duplicate_and_cross_campaign_rejected(self):
        self.insert()
        for overrides in ({},{"lineage_sha256":"9"*64},{"lineage_sha256":"9"*64,"campaign_id":self.other},
                          {"lineage_sha256":"9"*64,"run_id":"d"*32}):
            with self.subTest(overrides=overrides),self.assertRaises(sqlite3.IntegrityError):
                self.insert(**overrides)

    def test_invalid_fields_rejected(self):
        for overrides in ({"lineage_sha256":None},{"journal_sha256":"z"*64},{"review_sha256":"A"*64},
                          {"permission_sha256":"1"*63},{"permission_sha256":"1"*64+"\\x00suffix"},{"permission_sha256":b"1"*64},
                          {"source_audio_ms":7200001},{"source_start_ms":-1},
                          {"source_end_ms":601001},{"clip_audio_ms":1001},{"source_start_ms":600000.5},
                          {"segment_count":0},{"segment_count":65},{"word_count":2001},{"word_count":-1},
                          {"simulated":2},{"complete_evidence":1},{"recorded_at":-1}):
            with self.subTest(overrides=overrides),self.assertRaises(sqlite3.IntegrityError):
                self.insert(**overrides)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_clip_lineage").fetchone()[0],0)
