"""Transactional SQLite schema upgrades, including the original unversioned database."""
import sqlite3

SCHEMA_VERSION = 49


def migrate(conn: sqlite3.Connection) -> None:
    if conn.in_transaction:
        raise sqlite3.OperationalError("Migration requires an idle connection")
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if not 0 <= version <= SCHEMA_VERSION:
            raise sqlite3.OperationalError("Unsupported database schema version")
        if version < 1:
            conn.execute("""CREATE TABLE IF NOT EXISTS source_videos (
                path TEXT PRIMARY KEY,
                size_bytes INTEGER NOT NULL,
                mtime_ns INTEGER NOT NULL,
                rights_status TEXT NOT NULL DEFAULT 'unverified'
                    CHECK (rights_status IN ('unverified','approved','revoked'))
            )""")
            conn.execute("SELECT path, size_bytes, mtime_ns, rights_status FROM source_videos LIMIT 0")
            conn.execute("PRAGMA user_version = 1")
        if version < 2:
            conn.execute("""CREATE TABLE settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL
            )""")
            conn.execute("PRAGMA user_version = 2")
        if version < 3:
            conn.execute("""CREATE TABLE campaigns (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                topic TEXT NOT NULL DEFAULT '',
                automation_mode TEXT NOT NULL DEFAULT 'manual'
                    CHECK (automation_mode IN ('manual','semi_automatic','autonomous')),
                paused INTEGER NOT NULL DEFAULT 1 CHECK (paused IN (0,1)),
                daily_post_limit INTEGER NOT NULL DEFAULT 1
                    CHECK (daily_post_limit BETWEEN 1 AND 20),
                discovery_interval_minutes INTEGER NOT NULL DEFAULT 60
                    CHECK (discovery_interval_minutes BETWEEN 5 AND 1440)
            )""")
            conn.execute("PRAGMA user_version = 3")
        if version < 4:
            conn.execute("""CREATE TABLE campaign_sources (
                id TEXT PRIMARY KEY,
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                folder TEXT NOT NULL,
                include_json TEXT NOT NULL,
                exclude_json TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
                UNIQUE(campaign_id, folder)
            )""")
            conn.execute("""CREATE TABLE discovery_runs (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL REFERENCES campaign_sources(id),
                started_at INTEGER NOT NULL,
                outcome TEXT NOT NULL CHECK(outcome IN ('completed','failed')),
                matched INTEGER NOT NULL CHECK(matched >= 0)
            )""")
            conn.execute("CREATE INDEX discovery_runs_source_time ON discovery_runs(source_id, started_at)")
            conn.execute("""CREATE TABLE campaign_candidates (
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                path TEXT NOT NULL REFERENCES source_videos(path),
                PRIMARY KEY(campaign_id, path)
            )""")
            conn.execute("PRAGMA user_version = 4")
        if version < 5:
            conn.execute("""CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL REFERENCES campaign_sources(id),
                state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed','cancelled')),
                priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 100),
                created_at INTEGER NOT NULL,
                available_at INTEGER NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts >= 0),
                max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 10),
                lease_token TEXT,
                lease_until INTEGER,
                CHECK ((state='running' AND lease_token IS NOT NULL AND lease_until IS NOT NULL)
                    OR (state!='running' AND lease_token IS NULL AND lease_until IS NULL))
            )""")
            conn.execute("""CREATE UNIQUE INDEX jobs_one_active_source ON jobs(source_id)
                WHERE state IN ('queued','running')""")
            conn.execute("CREATE INDEX jobs_ready ON jobs(state, available_at, priority, created_at)")
            conn.execute("PRAGMA user_version = 5")
        if version < 6:
            conn.execute("""CREATE TABLE external_metadata (
                provider TEXT NOT NULL,
                source_id TEXT NOT NULL,
                creator_id TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                duration_seconds INTEGER CHECK(duration_seconds IS NULL OR duration_seconds >= 0),
                first_seen INTEGER NOT NULL,
                last_seen INTEGER NOT NULL,
                PRIMARY KEY(provider, source_id)
            )""")
            conn.execute("""CREATE TABLE campaign_external_candidates (
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                provider TEXT NOT NULL,
                source_id TEXT NOT NULL,
                PRIMARY KEY(campaign_id, provider, source_id),
                FOREIGN KEY(provider, source_id) REFERENCES external_metadata(provider, source_id)
            )""")
            conn.execute("PRAGMA user_version = 6")
        if version < 7:
            conn.execute("""CREATE TABLE local_permissions (
                campaign_id TEXT NOT NULL,
                path TEXT NOT NULL,
                sha256 TEXT NOT NULL CHECK(length(sha256)=64),
                evidence TEXT NOT NULL,
                recorded_at INTEGER NOT NULL,
                expires_at INTEGER CHECK(expires_at IS NULL OR expires_at>recorded_at),
                revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1)),
                PRIMARY KEY(campaign_id,path),
                FOREIGN KEY(campaign_id,path) REFERENCES campaign_candidates(campaign_id,path)
            )""")
            conn.execute("PRAGMA user_version = 7")
        if version < 8:
            conn.execute("""CREATE TABLE transcripts (
                id TEXT PRIMARY KEY,
                campaign_id TEXT NOT NULL,
                path TEXT NOT NULL,
                source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                simulated INTEGER NOT NULL CHECK(simulated IN (0,1)),
                audio_ms INTEGER NOT NULL CHECK(audio_ms>0),
                created_at INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                FOREIGN KEY(campaign_id,path) REFERENCES local_permissions(campaign_id,path)
            )""")
            conn.execute("CREATE INDEX transcripts_candidate ON transcripts(campaign_id,path,created_at)")
            conn.execute("PRAGMA user_version = 8")
        if version < 9:
            conn.execute("""CREATE TABLE clip_candidates (
                id TEXT PRIMARY KEY,
                transcript_id TEXT NOT NULL REFERENCES transcripts(id),
                transcript_sha256 TEXT NOT NULL CHECK(length(transcript_sha256)=64),
                source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
                start_ms INTEGER NOT NULL CHECK(start_ms>=0),
                end_ms INTEGER NOT NULL CHECK(end_ms>start_ms AND end_ms-start_ms BETWEEN 1000 AND 120000),
                score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
                method TEXT NOT NULL,
                settings_json TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','approved','rejected')),
                created_at INTEGER NOT NULL,
                reviewed_at INTEGER,
                CHECK((state='pending' AND reviewed_at IS NULL) OR
                      (state!='pending' AND reviewed_at IS NOT NULL)),
                UNIQUE(transcript_id,start_ms,end_ms,method)
            )""")
            conn.execute("CREATE INDEX clip_candidates_transcript ON clip_candidates(transcript_id,state)")
            conn.execute("PRAGMA user_version = 9")
        if version < 10:
            conn.execute("""CREATE TABLE rendered_clips (
                id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL REFERENCES clip_candidates(id),
                path TEXT NOT NULL,
                source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
                transcript_sha256 TEXT NOT NULL CHECK(length(transcript_sha256)=64),
                reviewed_at INTEGER NOT NULL,
                output_sha256 TEXT NOT NULL CHECK(length(output_sha256)=64),
                size_bytes INTEGER NOT NULL CHECK(size_bytes>0),
                duration_seconds REAL NOT NULL CHECK(duration_seconds>0),
                width INTEGER NOT NULL CHECK(width>0),
                height INTEGER NOT NULL CHECK(height>0),
                profile TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('prepared','exported','failed'))
            )""")
            conn.execute("""CREATE UNIQUE INDEX rendered_clips_reserved_path ON rendered_clips(path)
                WHERE state IN ('prepared','exported')""")
            conn.execute("CREATE INDEX rendered_clips_candidate ON rendered_clips(candidate_id,created_at)")
            conn.execute("PRAGMA user_version = 10")
        if version < 11:
            conn.execute("""ALTER TABLE rendered_clips ADD COLUMN caption_sha256 TEXT
                CHECK(caption_sha256 IS NULL OR length(caption_sha256)=64)""")
            conn.execute("ALTER TABLE rendered_clips ADD COLUMN export_token TEXT")
            conn.execute("ALTER TABLE rendered_clips ADD COLUMN export_until INTEGER")
            conn.execute("ALTER TABLE rendered_clips ADD COLUMN reconciled_at INTEGER")
            conn.execute("PRAGMA user_version = 11")
        if version < 12:
            conn.execute("""CREATE TABLE media_slots (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL CHECK(kind IN ('render','transcribe','inspect')),
                started_at INTEGER NOT NULL CHECK(started_at>=0)
            )""")
            conn.execute("PRAGMA user_version = 12")
        if version < 13:
            conn.execute("""CREATE TABLE crop_plans (
                id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL REFERENCES clip_candidates(id),
                sha256 TEXT NOT NULL UNIQUE CHECK(length(sha256)=64),
                payload_json TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )""")
            conn.execute("CREATE INDEX crop_plans_candidate ON crop_plans(candidate_id,created_at)")
            conn.execute("""ALTER TABLE rendered_clips ADD COLUMN crop_plan_sha256 TEXT
                CHECK(crop_plan_sha256 IS NULL OR length(crop_plan_sha256)=64)""")
            conn.execute("PRAGMA user_version = 13")
        if version < 14:
            conn.execute("""CREATE TABLE media_tasks (
                id TEXT PRIMARY KEY,
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                kind TEXT NOT NULL CHECK(kind IN ('transcribe','render')),
                request_json TEXT NOT NULL,
                request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
                state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed','review_required','cancelled')),
                priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 100),
                attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
                created_at INTEGER NOT NULL,
                slot_id TEXT UNIQUE REFERENCES media_slots(id),
                result_id TEXT,
                CHECK((state='running')=(slot_id IS NOT NULL))
            )""")
            conn.execute("""CREATE UNIQUE INDEX media_tasks_active_request ON media_tasks(request_sha256)
                WHERE state IN ('queued','running','review_required')""")
            conn.execute("CREATE INDEX media_tasks_schedule ON media_tasks(state,priority,created_at)")
            conn.execute("PRAGMA user_version = 14")
        if version < 15:
            conn.execute("""CREATE TABLE workflow_policies (
                campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),
                enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
                min_ms INTEGER NOT NULL CHECK(min_ms>=1000),
                target_ms INTEGER NOT NULL CHECK(target_ms>=min_ms),
                max_ms INTEGER NOT NULL CHECK(max_ms>=target_ms AND max_ms<=120000),
                candidate_limit INTEGER NOT NULL CHECK(candidate_limit BETWEEN 1 AND 50)
            )""")
            conn.execute("""CREATE TABLE highlight_runs (
                transcript_id TEXT PRIMARY KEY REFERENCES transcripts(id),
                task_id TEXT NOT NULL UNIQUE REFERENCES media_tasks(id),
                transcript_sha256 TEXT NOT NULL CHECK(length(transcript_sha256)=64),
                settings_json TEXT NOT NULL,
                candidate_ids_json TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )""")
            conn.execute("PRAGMA user_version = 15")
        if version < 16:
            conn.execute("""CREATE TABLE render_policies (
                campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),
                enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
                folder TEXT NOT NULL,
                profile TEXT NOT NULL,
                allow_cpu_fallback INTEGER NOT NULL CHECK(allow_cpu_fallback IN (0,1)),
                cursor TEXT NOT NULL DEFAULT ''
            )""")
            conn.execute("""CREATE TABLE render_runs (
                candidate_id TEXT PRIMARY KEY REFERENCES clip_candidates(id),
                task_id TEXT NOT NULL UNIQUE REFERENCES media_tasks(id),
                created_at INTEGER NOT NULL
            )""")
            conn.execute("PRAGMA user_version = 16")
        if version < 17:
            conn.execute("""CREATE TABLE transcription_policies (
                campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),
                enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
                seconds INTEGER NOT NULL CHECK(seconds BETWEEN 1 AND 600),
                device TEXT NOT NULL CHECK(device IN ('cpu','cuda')),
                cursor TEXT NOT NULL DEFAULT ''
            )""")
            conn.execute("""CREATE TABLE transcription_runs (
                campaign_id TEXT NOT NULL,
                path TEXT NOT NULL,
                permission_sha256 TEXT NOT NULL CHECK(length(permission_sha256)=64),
                task_id TEXT NOT NULL UNIQUE REFERENCES media_tasks(id),
                created_at INTEGER NOT NULL,
                PRIMARY KEY(campaign_id,path,permission_sha256),
                FOREIGN KEY(campaign_id,path) REFERENCES campaign_candidates(campaign_id,path)
            )""")
            conn.execute("""CREATE TABLE highlight_deferrals (
                task_id TEXT PRIMARY KEY REFERENCES media_tasks(id),
                visits INTEGER NOT NULL CHECK(visits>=1)
            )""")
            conn.execute("PRAGMA user_version = 17")
        if version < 18:
            conn.execute("""CREATE TABLE inspection_runs (
                id TEXT PRIMARY KEY,
                campaign_id TEXT NOT NULL,
                path TEXT NOT NULL,
                source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
                permission_sha256 TEXT NOT NULL CHECK(length(permission_sha256)=64),
                started_at INTEGER NOT NULL CHECK(started_at>=0),
                finished_at INTEGER CHECK(finished_at>=started_at),
                state TEXT NOT NULL CHECK(state IN ('running','completed','failed')),
                error_code TEXT CHECK(error_code IN ('inspection_failed','source_changed','invalid_result')),
                duration_seconds REAL CHECK(duration_seconds>0),
                width INTEGER CHECK(width BETWEEN 1 AND 16384),
                height INTEGER CHECK(height BETWEEN 1 AND 16384),
                frame_rate REAL CHECK(frame_rate>0 AND frame_rate<=1000),
                has_audio INTEGER CHECK(has_audio IN (0,1)),
                CHECK((state='running')=(finished_at IS NULL)),
                CHECK((state='failed')=(error_code IS NOT NULL)),
                CHECK((state='completed')=(duration_seconds IS NOT NULL AND width IS NOT NULL
                    AND height IS NOT NULL AND has_audio IS NOT NULL)),
                FOREIGN KEY(campaign_id,path) REFERENCES campaign_candidates(campaign_id,path)
            )""")
            conn.execute("CREATE INDEX inspection_runs_source ON inspection_runs(campaign_id,path,started_at,id)")
            conn.execute("PRAGMA user_version = 18")
        if version < 19:
            conn.execute("""CREATE TABLE long_transcription_runs (
                id TEXT PRIMARY KEY,
                campaign_id TEXT NOT NULL,
                path TEXT NOT NULL,
                permission_sha256 TEXT NOT NULL CHECK(length(permission_sha256)=64),
                provider TEXT NOT NULL, model TEXT NOT NULL,
                config_sha256 TEXT NOT NULL CHECK(length(config_sha256)=64),
                simulated INTEGER NOT NULL CHECK(simulated IN (0,1)),
                device TEXT NOT NULL CHECK(device IN ('cpu','cuda')),
                total_ms INTEGER NOT NULL CHECK(total_ms BETWEEN 1 AND 7200000),
                core_ms INTEGER NOT NULL, context_ms INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                FOREIGN KEY(campaign_id,path) REFERENCES campaign_candidates(campaign_id,path)
            )""")
            conn.execute("""CREATE TABLE long_transcription_windows (
                run_id TEXT NOT NULL REFERENCES long_transcription_runs(id),
                window_index INTEGER NOT NULL CHECK(window_index BETWEEN 0 AND 255),
                state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed')),
                attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
                slot_id TEXT UNIQUE REFERENCES media_slots(id),
                error_code TEXT CHECK(error_code IN ('window_failed','source_changed','interrupted')),
                payload_json TEXT,
                payload_sha256 TEXT CHECK(length(payload_sha256)=64),
                PRIMARY KEY(run_id,window_index),
                CHECK((state='running')=(slot_id IS NOT NULL)),
                CHECK((state='failed')=(error_code IS NOT NULL)),
                CHECK((state='completed')=(payload_json IS NOT NULL AND payload_sha256 IS NOT NULL)),
                CHECK((payload_json IS NULL)=(payload_sha256 IS NULL))
            )""")
            conn.execute("""CREATE UNIQUE INDEX long_run_one_active ON long_transcription_windows(run_id)
                WHERE state='running'""")
            conn.execute("PRAGMA user_version = 19")
        if version < 20:
            conn.execute("""CREATE TABLE local_models (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL UNIQUE,
                directory TEXT NOT NULL UNIQUE,
                assets_sha256 TEXT NOT NULL CHECK(length(assets_sha256)=64),
                manifest_json TEXT NOT NULL,
                registered_at INTEGER NOT NULL CHECK(registered_at>=0)
            )""")
            conn.execute("""CREATE TABLE campaign_model_preferences (
                campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),
                model_id TEXT NOT NULL REFERENCES local_models(id),
                config_json TEXT NOT NULL,
                config_sha256 TEXT NOT NULL CHECK(length(config_sha256)=64),
                updated_at INTEGER NOT NULL CHECK(updated_at>=0)
            )""")
            conn.execute("PRAGMA user_version = 20")
        if version < 21:
            conn.execute("""CREATE TABLE transcription_cache (
                cache_key TEXT PRIMARY KEY CHECK(length(cache_key)=64),
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                run_id TEXT NOT NULL,
                window_index INTEGER NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at>=0),
                last_used INTEGER NOT NULL CHECK(last_used>=created_at),
                FOREIGN KEY(run_id,window_index) REFERENCES long_transcription_windows(run_id,window_index)
            )""")
            conn.execute("""CREATE TABLE transcription_cache_stats (
                campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),
                hits INTEGER NOT NULL CHECK(hits>=0),
                misses INTEGER NOT NULL CHECK(misses>=0)
            )""")
            conn.execute("CREATE INDEX transcription_cache_retention ON transcription_cache(campaign_id,last_used)")
            conn.execute("PRAGMA user_version = 21")
        if version < 22:
            conn.execute("""CREATE TABLE crop_generation_tasks (
                id TEXT PRIMARY KEY,
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                candidate_id TEXT NOT NULL REFERENCES clip_candidates(id),
                request_json TEXT NOT NULL,
                request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
                state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed','cancelled')),
                attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
                slot_id TEXT UNIQUE REFERENCES media_slots(id),
                plan_id TEXT REFERENCES crop_plans(id),
                created_at INTEGER NOT NULL,
                CHECK((state='running')=(slot_id IS NOT NULL)),
                CHECK((state='completed')=(plan_id IS NOT NULL))
            )""")
            conn.execute("""CREATE UNIQUE INDEX crop_generation_active_request ON crop_generation_tasks(request_sha256)
                WHERE state IN ('queued','running','completed')""")
            conn.execute("CREATE INDEX crop_generation_schedule ON crop_generation_tasks(campaign_id,state,created_at,id)")
            conn.execute("PRAGMA user_version = 22")
        if version < 23:
            conn.execute("""CREATE TABLE crop_generation_policies (
                campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),
                enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
                model_sha256 TEXT NOT NULL,
                interval_ms INTEGER NOT NULL CHECK(interval_ms BETWEEN 2000 AND 10000),
                cursor TEXT NOT NULL DEFAULT ''
            )""")
            conn.execute("PRAGMA user_version = 23")
        if version < 24:
            conn.execute("""CREATE TABLE timeline_revisions (
                candidate_id TEXT NOT NULL REFERENCES clip_candidates(id),
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 10000),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at>=0),
                PRIMARY KEY(candidate_id,revision)
            )""")
            conn.execute("PRAGMA user_version = 24")
        if version < 25:
            conn.execute("""CREATE TABLE caption_revisions (
                candidate_id TEXT NOT NULL REFERENCES clip_candidates(id),
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 10000),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at>=0),
                approved_at INTEGER CHECK(approved_at>=created_at),
                PRIMARY KEY(candidate_id,revision)
            )""")
            conn.execute("PRAGMA user_version = 25")
        if version < 26:
            conn.execute("""CREATE TABLE export_caption_revisions (
                clip_id TEXT PRIMARY KEY REFERENCES rendered_clips(id),
                candidate_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                revision_sha256 TEXT NOT NULL CHECK(length(revision_sha256)=64),
                FOREIGN KEY(candidate_id,revision) REFERENCES caption_revisions(candidate_id,revision)
            )""")
            conn.execute("PRAGMA user_version = 26")
        if version < 27:
            conn.execute("""CREATE TABLE branding_templates (
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                template_id TEXT NOT NULL,
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 10000),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at>=0),
                PRIMARY KEY(campaign_id,template_id,revision)
            )""")
            conn.execute("PRAGMA user_version = 27")
        if version < 28:
            conn.execute("""CREATE TABLE scheduler_state (
                id INTEGER PRIMARY KEY CHECK(id=1),
                state TEXT NOT NULL CHECK(state IN ('stopped','ready','running','stopping','interrupted')),
                cursor TEXT NOT NULL DEFAULT '',
                token TEXT,
                campaign_id TEXT,
                revision INTEGER NOT NULL CHECK(revision>=0),
                CHECK((state IN ('running','stopping','interrupted'))=(token IS NOT NULL)),
                CHECK((token IS NULL)=(campaign_id IS NULL))
            )""")
            conn.execute("INSERT INTO scheduler_state VALUES (1,'stopped','',NULL,NULL,0)")
            conn.execute("PRAGMA user_version = 28")
        if version < 29:
            conn.execute("""CREATE TABLE scheduler_campaign_schedules (
                campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 1000000),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                last_dispatch INTEGER CHECK(last_dispatch>=0)
            )""")
            conn.execute("PRAGMA user_version = 29")
        if version < 30:
            conn.execute("""CREATE TABLE activity_events (
                slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 1000),
                sequence INTEGER NOT NULL UNIQUE CHECK(sequence BETWEEN 1 AND 9007199254740991),
                timestamp INTEGER NOT NULL CHECK(timestamp BETWEEN 0 AND 4102444800),
                event TEXT NOT NULL CHECK(length(event)<=64),
                severity TEXT NOT NULL CHECK(severity IN ('info','warning','error')),
                category TEXT NOT NULL CHECK(length(category)<=32)
            )""")
            conn.execute("PRAGMA user_version = 30")
        if version < 31:
            conn.execute("""CREATE TABLE mock_accounts (
                id TEXT PRIMARY KEY CHECK(length(id)=32),
                platform TEXT NOT NULL CHECK(platform IN ('youtube','instagram','facebook','tiktok','snapchat')),
                state TEXT NOT NULL CHECK(state IN ('disconnected','authorized','revoked')),
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 1000000),
                updated_at INTEGER NOT NULL CHECK(updated_at BETWEEN 0 AND 4102444800),
                expires_at INTEGER CHECK(expires_at>updated_at AND expires_at<=4102444800),
                CHECK((state='authorized')=(expires_at IS NOT NULL))
            )""")
            conn.execute("PRAGMA user_version = 31")
        if version < 32:
            conn.execute("""CREATE TABLE publication_drafts (
                id TEXT PRIMARY KEY CHECK(length(id)=32),
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                clip_id TEXT NOT NULL REFERENCES rendered_clips(id),
                account_id TEXT NOT NULL REFERENCES mock_accounts(id),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                provenance_sha256 TEXT NOT NULL CHECK(length(provenance_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at BETWEEN 0 AND 4102444800),
                UNIQUE(clip_id,account_id)
            )""")
            conn.execute("CREATE INDEX publication_drafts_campaign ON publication_drafts(campaign_id,id)")
            conn.execute("PRAGMA user_version = 32")
        if version < 33:
            conn.execute("""CREATE TABLE mock_publication_slots (
                draft_id TEXT PRIMARY KEY REFERENCES publication_drafts(id),
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                account_id TEXT NOT NULL REFERENCES mock_accounts(id),
                scheduled_at INTEGER NOT NULL CHECK(scheduled_at BETWEEN 0 AND 4102444800),
                timezone TEXT NOT NULL CHECK(length(timezone) BETWEEN 1 AND 100),
                spacing_seconds INTEGER NOT NULL CHECK(spacing_seconds BETWEEN 60 AND 86400),
                created_at INTEGER NOT NULL CHECK(created_at BETWEEN 0 AND scheduled_at),
                UNIQUE(campaign_id,scheduled_at),
                UNIQUE(account_id,scheduled_at)
            )""")
            conn.execute("CREATE INDEX mock_slots_campaign_time ON mock_publication_slots(campaign_id,scheduled_at)")
            conn.execute("PRAGMA user_version = 33")
        if version < 34:
            conn.execute("""CREATE TABLE mock_publication_attempts (
                draft_id TEXT NOT NULL REFERENCES mock_publication_slots(draft_id),
                attempt INTEGER NOT NULL CHECK(attempt BETWEEN 1 AND 3),
                idempotency_key TEXT NOT NULL CHECK(length(idempotency_key)=64),
                state TEXT NOT NULL CHECK(state IN ('pending','ambiguous','accepted','not_found','rate_limited','rejected')),
                started_at INTEGER NOT NULL CHECK(started_at BETWEEN 0 AND 4102444800),
                updated_at INTEGER NOT NULL CHECK(updated_at BETWEEN started_at AND 4102444800),
                retry_at INTEGER CHECK(retry_at>updated_at AND retry_at<=4102444800),
                CHECK((state IN ('not_found','rate_limited'))=(retry_at IS NOT NULL)),
                PRIMARY KEY(draft_id,attempt)
            )""")
            conn.execute("PRAGMA user_version = 34")
        if version < 35:
            conn.execute("""CREATE TABLE metadata_revisions (
                candidate_id TEXT NOT NULL REFERENCES clip_candidates(id),
                platform TEXT NOT NULL CHECK(platform IN ('youtube','instagram','facebook','tiktok','snapchat')),
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 1000),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at BETWEEN 0 AND 4102444800),
                approved_at INTEGER CHECK(approved_at BETWEEN created_at AND 4102444800),
                PRIMARY KEY(candidate_id,platform,revision)
            )""")
            conn.execute("PRAGMA user_version = 35")
        if version < 36:
            conn.execute("""CREATE TABLE translation_revisions (
                clip_id TEXT NOT NULL REFERENCES rendered_clips(id),
                target_language TEXT NOT NULL CHECK(length(target_language) BETWEEN 2 AND 16),
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 1000),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at BETWEEN 0 AND 4102444800),
                approved_at INTEGER CHECK(approved_at BETWEEN created_at AND 4102444800),
                PRIMARY KEY(clip_id,target_language,revision)
            )""")
            conn.execute("PRAGMA user_version = 36")
        if version < 37:
            conn.execute("""CREATE TABLE synthetic_daily_metrics (
                draft_id TEXT NOT NULL REFERENCES publication_drafts(id),
                day_utc INTEGER NOT NULL CHECK(day_utc BETWEEN 0 AND 4102358400 AND day_utc%86400=0),
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                imported_at INTEGER NOT NULL CHECK(imported_at BETWEEN day_utc+86400 AND 4102444800),
                PRIMARY KEY(draft_id,day_utc)
            )""")
            conn.execute("PRAGMA user_version = 37")
        if version < 38:
            conn.execute("""CREATE TABLE synthetic_learning_revisions (
                campaign_id TEXT NOT NULL REFERENCES campaigns(id),
                revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 1000),
                semantic INTEGER NOT NULL CHECK(semantic BETWEEN 0 AND 100),
                action TEXT NOT NULL CHECK(action IN ('apply','reset')),
                evidence_json TEXT NOT NULL CHECK(length(evidence_json)<=4096),
                evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256)=64),
                created_at INTEGER NOT NULL CHECK(created_at BETWEEN 0 AND 4102444800),
                PRIMARY KEY(campaign_id,revision)
            )""")
            conn.execute("PRAGMA user_version = 38")
        if version < 39:
            conn.execute("""CREATE TABLE media_runtime_attempts (
                task_id TEXT NOT NULL REFERENCES media_tasks(id),
                attempt INTEGER NOT NULL CHECK(attempt BETWEEN 1 AND 3),
                started_at INTEGER NOT NULL CHECK(started_at BETWEEN 0 AND 4102444800),
                state TEXT NOT NULL CHECK(state IN ('running','completed','failed','review_required','interrupted')),
                elapsed_ms INTEGER CHECK(elapsed_ms BETWEEN 0 AND 604800000),
                CHECK(state NOT IN ('running','interrupted') OR elapsed_ms IS NULL),
                PRIMARY KEY(task_id,attempt)
            )""")
            conn.execute("CREATE INDEX media_runtime_started ON media_runtime_attempts(started_at,task_id)")
            conn.execute("PRAGMA user_version = 39")
        if version < 40:
            conn.execute("""CREATE TABLE long_window_attempt_evidence (
                run_id TEXT NOT NULL,
                window_index INTEGER NOT NULL CHECK(window_index BETWEEN 0 AND 255),
                attempt INTEGER NOT NULL CHECK(attempt BETWEEN 1 AND 3),
                config_sha256 TEXT NOT NULL CHECK(length(config_sha256)=64),
                review_sha256 TEXT NOT NULL CHECK(length(review_sha256)=64),
                started_at INTEGER NOT NULL CHECK(started_at>=0),
                state TEXT NOT NULL CHECK(state IN ('running','completed','failed','interrupted')),
                payload_sha256 TEXT CHECK(length(payload_sha256)=64),
                error_code TEXT CHECK(error_code IN ('window_failed','source_changed','interrupted')),
                CHECK((state='completed')=(payload_sha256 IS NOT NULL)),
                CHECK((state IN ('failed','interrupted'))=(error_code IS NOT NULL)),
                CHECK(state!='interrupted' OR error_code='interrupted'),
                CHECK(state!='failed' OR error_code!='interrupted'),
                PRIMARY KEY(run_id,window_index,attempt),
                FOREIGN KEY(run_id,window_index) REFERENCES long_transcription_windows(run_id,window_index)
            )""")
            conn.execute("PRAGMA user_version = 40")
        if version < 41:
            from .long_lineage_schema import DDL
            for statement in DDL:
                conn.execute(statement)
            conn.execute("PRAGMA user_version = 41")
        if version < 42:
            from .advisory_edit_schema import DDL
            for statement in DDL:
                conn.execute(statement)
            conn.execute("PRAGMA user_version = 42")
        if version < 43:
            from .advisory_caption_schema import DDL
            for statement in DDL:
                conn.execute(statement)
            conn.execute("PRAGMA user_version = 43")
        if version < 44:
            from .advisory_caption_generation import DDL,new_generation,read_locked
            conn.execute(DDL)
            conn.execute("INSERT INTO advisory_caption_generation VALUES (1,?,NULL,NULL)",(new_generation(),))
            read_locked(conn)
            conn.execute("PRAGMA user_version = 44")
        if version < 45:
            from .long_execution_schema import DDL
            for statement in DDL:
                conn.execute(statement)
            conn.execute("PRAGMA user_version = 45")
        if version < 46:
            from .local_write_recovery import initialize_46_locked
            initialize_46_locked(conn)
            conn.execute("PRAGMA user_version = 46")
        if version < 47:
            from .local_write_recovery import upgrade_47_locked
            upgrade_47_locked(conn)
            conn.execute("PRAGMA user_version = 47")
        if version < 48:
            from .local_write_recovery import upgrade_48_locked
            upgrade_48_locked(conn)
            conn.execute("PRAGMA user_version = 48")
        if version < 49:
            from .local_write_recovery import upgrade_49_locked
            upgrade_49_locked(conn)
            conn.execute("PRAGMA user_version = 49")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
