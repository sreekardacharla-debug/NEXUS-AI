import sqlite3
from pathlib import Path
from .auth import current_user_id, user_database_path
from contextlib import contextmanager
from .config import DB_PATH as DEFAULT_DB_PATH
from .sqlite_runtime import configure_connection, enable_wal

@contextmanager
def db():
    active_user = current_user_id.get()
    path = user_database_path(active_user) if active_user else DEFAULT_DB_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
    configure_connection(conn)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with db() as c:
        enable_wal(c)
        c.executescript('''
        CREATE TABLE IF NOT EXISTS job_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
          level TEXT NOT NULL DEFAULT 'info', event TEXT NOT NULL,
          detail TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_job_events_job ON job_events(job_id,id);
        CREATE TABLE IF NOT EXISTS durable_jobs (
          id TEXT PRIMARY KEY, job_type TEXT NOT NULL, payload TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
          max_attempts INTEGER NOT NULL DEFAULT 3, progress REAL NOT NULL DEFAULT 0,
          progress_note TEXT, result TEXT, error TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
          run_after REAL NOT NULL DEFAULT 0, lease_until REAL, worker_id TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          started_at TEXT, completed_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_durable_jobs_claim ON durable_jobs(status, run_after, created_at);
        CREATE TABLE IF NOT EXISTS benchmark_runs (
          id TEXT PRIMARY KEY, provider_id INTEGER NOT NULL, provider_name TEXT NOT NULL,
          suite_version TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
          model_count INTEGER NOT NULL DEFAULT 0, case_count INTEGER NOT NULL DEFAULT 0,
          summary TEXT, error TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          started_at TEXT, completed_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_benchmark_runs_created ON benchmark_runs(created_at DESC);
        CREATE TABLE IF NOT EXISTS benchmark_results (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, provider_id INTEGER NOT NULL,
          model_id TEXT NOT NULL, category TEXT NOT NULL, case_id TEXT NOT NULL,
          case_title TEXT NOT NULL, score REAL NOT NULL DEFAULT 0,
          passed_checks INTEGER NOT NULL DEFAULT 0, total_checks INTEGER NOT NULL DEFAULT 0,
          latency_ms INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
          rubric TEXT NOT NULL DEFAULT '{}', response_excerpt TEXT, error TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(run_id,model_id,case_id),
          FOREIGN KEY(run_id) REFERENCES benchmark_runs(id)
        );
        CREATE INDEX IF NOT EXISTS idx_benchmark_results_run ON benchmark_results(run_id,model_id,category);
        CREATE TABLE IF NOT EXISTS orchestrator_runs (id TEXT PRIMARY KEY, goal TEXT NOT NULL, project TEXT NOT NULL DEFAULT 'default', status TEXT NOT NULL, plan TEXT, final_result TEXT, error TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS orchestrator_tasks (id TEXT PRIMARY KEY, run_id TEXT NOT NULL, task_key TEXT NOT NULL, title TEXT NOT NULL, objective TEXT NOT NULL, category TEXT NOT NULL, dependencies TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'queued', assigned_model TEXT, attempts INTEGER NOT NULL DEFAULT 0, duration_ms INTEGER, output TEXT, error TEXT, started_at TEXT, completed_at TEXT, UNIQUE(run_id, task_key), FOREIGN KEY(run_id) REFERENCES orchestrator_runs(id));
        CREATE INDEX IF NOT EXISTS idx_orchestrator_tasks_run ON orchestrator_tasks(run_id);
        CREATE TABLE IF NOT EXISTS orchestrator_task_proposals (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, source_task TEXT NOT NULL,
          title TEXT NOT NULL, objective TEXT NOT NULL, category TEXT NOT NULL,
          depends_on_json TEXT NOT NULL DEFAULT '[]', rationale TEXT NOT NULL DEFAULT '',
          proposed_by TEXT, status TEXT NOT NULL DEFAULT 'pending',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, reviewed_at TEXT,
          FOREIGN KEY(run_id) REFERENCES orchestrator_runs(id)
        );
        CREATE INDEX IF NOT EXISTS idx_task_proposals_run ON orchestrator_task_proposals(run_id,status,created_at);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_task_proposals_unique_title ON orchestrator_task_proposals(run_id,title COLLATE NOCASE);
        CREATE TABLE IF NOT EXISTS team_handoffs (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, from_task TEXT, to_task TEXT,
          from_agent TEXT, to_agent TEXT, handoff_type TEXT NOT NULL,
          summary TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '{}',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_team_handoffs_run ON team_handoffs(run_id,created_at);
        CREATE TABLE IF NOT EXISTS team_shared_context (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, project TEXT NOT NULL,
          scope TEXT NOT NULL DEFAULT 'team', task_key TEXT, title TEXT NOT NULL, content TEXT NOT NULL,
          source TEXT NOT NULL DEFAULT 'user', created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_team_context_run ON team_shared_context(run_id,created_at);
        CREATE TABLE IF NOT EXISTS council_deliberations (
          id TEXT PRIMARY KEY, goal TEXT NOT NULL, project TEXT NOT NULL DEFAULT 'default',
          status TEXT NOT NULL, transcript TEXT, consensus TEXT, disagreements TEXT,
          confidence TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS council_messages (
          id TEXT PRIMARY KEY, deliberation_id TEXT NOT NULL, sequence INTEGER NOT NULL,
          round TEXT NOT NULL, from_role TEXT NOT NULL, to_role TEXT, model_id TEXT,
          content TEXT, error TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(deliberation_id,sequence),
          FOREIGN KEY(deliberation_id) REFERENCES council_deliberations(id)
        );
        CREATE INDEX IF NOT EXISTS idx_council_messages_run ON council_messages(deliberation_id,sequence);
        CREATE TABLE IF NOT EXISTS council_resolutions (
          id TEXT PRIMARY KEY, deliberation_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL,
          coordinator_model TEXT, resolution_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(deliberation_id) REFERENCES council_deliberations(id)
        );
        CREATE TABLE IF NOT EXISTS agent_task_reviews (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, task_id TEXT NOT NULL,
          reviewer_model TEXT, quality_score INTEGER NOT NULL, verdict TEXT NOT NULL,
          strengths TEXT, gaps TEXT, feedback TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_agent_reviews_task ON agent_task_reviews(task_id);
        CREATE TABLE IF NOT EXISTS agent_performance (
          provider_id INTEGER NOT NULL DEFAULT 0, model_id TEXT NOT NULL, category TEXT NOT NULL,
          completed_count INTEGER NOT NULL DEFAULT 0, failed_count INTEGER NOT NULL DEFAULT 0,
          quality_total REAL NOT NULL DEFAULT 0, quality_count INTEGER NOT NULL DEFAULT 0,
          user_rating_total REAL NOT NULL DEFAULT 0, user_rating_count INTEGER NOT NULL DEFAULT 0,
          avg_duration_ms INTEGER NOT NULL DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(provider_id,model_id,category)
        );
        CREATE INDEX IF NOT EXISTS idx_agent_performance_rank ON agent_performance(category,updated_at DESC);
        CREATE TABLE IF NOT EXISTS agent_task_feedback (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, task_id TEXT NOT NULL UNIQUE,
          provider_id INTEGER NOT NULL DEFAULT 0, model_id TEXT NOT NULL, category TEXT NOT NULL,
          rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), note TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS specialist_agents (
          id TEXT PRIMARY KEY, category TEXT NOT NULL, agent_name TEXT NOT NULL,
          provider_id INTEGER NOT NULL, provider_name TEXT NOT NULL, model_id TEXT NOT NULL,
          focus TEXT NOT NULL, instructions TEXT NOT NULL, system_prompt TEXT NOT NULL,
          config_json TEXT NOT NULL DEFAULT '{}', score REAL NOT NULL DEFAULT 0,
          evidence_json TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'active',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(category,provider_id,model_id)
        );
        CREATE INDEX IF NOT EXISTS idx_specialist_agents_category ON specialist_agents(category,status,score DESC);
        CREATE TABLE IF NOT EXISTS specialist_agent_memories (
          id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, project TEXT NOT NULL DEFAULT 'default',
          kind TEXT NOT NULL DEFAULT 'lesson', title TEXT NOT NULL, content TEXT NOT NULL,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(agent_id) REFERENCES specialist_agents(id) ON DELETE CASCADE,
          UNIQUE(agent_id,project,title)
        );
        CREATE INDEX IF NOT EXISTS idx_specialist_agent_memory ON specialist_agent_memories(agent_id,project,updated_at DESC);
        CREATE INDEX IF NOT EXISTS idx_agent_feedback_model ON agent_task_feedback(provider_id,model_id,category);
        CREATE TABLE IF NOT EXISTS memory_reviews (
          id TEXT PRIMARY KEY, memory_id TEXT NOT NULL, project TEXT NOT NULL,
          verdict TEXT NOT NULL, note TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS workflow_steps (
          id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, step_index INTEGER NOT NULL,
          title TEXT NOT NULL, objective TEXT NOT NULL, assigned_model TEXT,
          status TEXT NOT NULL DEFAULT 'queued', output TEXT, error TEXT,
          started_at TEXT, completed_at TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(workflow_id, step_index)
        );
        CREATE INDEX IF NOT EXISTS idx_workflow_steps_run ON workflow_steps(workflow_id, step_index);
        CREATE TABLE IF NOT EXISTS memories (
          id TEXT PRIMARY KEY, project TEXT NOT NULL DEFAULT 'default', kind TEXT NOT NULL,
          title TEXT NOT NULL, content TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '[]',
          source_ref TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_memories_project_updated ON memories(project, updated_at DESC);
        CREATE TABLE IF NOT EXISTS providers (
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, base_url TEXT NOT NULL,
          api_key TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS models (
          id INTEGER PRIMARY KEY AUTOINCREMENT, provider_id INTEGER NOT NULL, model_id TEXT NOT NULL,
          display_name TEXT NOT NULL, categories TEXT NOT NULL DEFAULT '[]', score REAL NOT NULL DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'discovered', last_checked TEXT,
          pricing_json TEXT NOT NULL DEFAULT '{}', verified_free INTEGER NOT NULL DEFAULT 0,
          tool_calling_hint INTEGER NOT NULL DEFAULT 0, context_length INTEGER,
          UNIQUE(provider_id, model_id), FOREIGN KEY(provider_id) REFERENCES providers(id)
        );
        CREATE TABLE IF NOT EXISTS model_evaluations (
          id INTEGER PRIMARY KEY AUTOINCREMENT, provider_id INTEGER NOT NULL, model_id TEXT NOT NULL,
          category TEXT NOT NULL, score REAL NOT NULL, latency_ms INTEGER NOT NULL,
          response_excerpt TEXT, status TEXT NOT NULL, evaluated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(provider_id) REFERENCES providers(id)
        );
        CREATE TABLE IF NOT EXISTS model_category_scores (
          provider_id INTEGER NOT NULL, model_id TEXT NOT NULL, category TEXT NOT NULL,
          score REAL NOT NULL, status TEXT NOT NULL, evaluated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(provider_id,model_id,category), FOREIGN KEY(provider_id) REFERENCES providers(id)
        );
        CREATE TABLE IF NOT EXISTS model_runtime_health (
          provider_id INTEGER NOT NULL, model_id TEXT NOT NULL,
          success_count INTEGER NOT NULL DEFAULT 0, failure_count INTEGER NOT NULL DEFAULT 0,
          consecutive_failures INTEGER NOT NULL DEFAULT 0, avg_latency_ms REAL NOT NULL DEFAULT 0,
          cooldown_until REAL NOT NULL DEFAULT 0, last_error TEXT,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(provider_id,model_id), FOREIGN KEY(provider_id) REFERENCES providers(id)
        );
        CREATE TABLE IF NOT EXISTS provider_usage_events (
          id TEXT PRIMARY KEY, provider_id INTEGER, provider_name TEXT NOT NULL,
          model_id TEXT NOT NULL, operation TEXT NOT NULL, status TEXT NOT NULL,
          prompt_tokens INTEGER, completion_tokens INTEGER, total_tokens INTEGER,
          total_tokens_derived INTEGER NOT NULL DEFAULT 0,
          reported_cost REAL, cost_currency TEXT,
          usage_source TEXT NOT NULL DEFAULT 'not_returned',
          duration_ms INTEGER NOT NULL DEFAULT 0, error_type TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_provider_usage_created ON provider_usage_events(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_provider_usage_provider ON provider_usage_events(provider_id,created_at DESC);
        CREATE TABLE IF NOT EXISTS provider_usage_policies (
          provider_id INTEGER PRIMARY KEY, daily_request_limit INTEGER NOT NULL DEFAULT 0,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(provider_id) REFERENCES providers(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS council_runs (
          id TEXT PRIMARY KEY, goal TEXT NOT NULL, project TEXT NOT NULL DEFAULT 'default', status TEXT NOT NULL,
          transcript TEXT, final_decision TEXT, error TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS workflows (
          id TEXT PRIMARY KEY, goal TEXT NOT NULL, project TEXT NOT NULL DEFAULT 'default', status TEXT NOT NULL,
          plan TEXT, step_results TEXT, final_result TEXT, error TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS research_runs (
          id TEXT PRIMARY KEY, goal TEXT NOT NULL, source_ids TEXT NOT NULL, project TEXT NOT NULL DEFAULT 'default',
          status TEXT NOT NULL, findings TEXT, final_report TEXT, error TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS research_search_config (
          id INTEGER PRIMARY KEY CHECK(id=1), encrypted_api_key TEXT NOT NULL,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS research_search_audit (
          id INTEGER PRIMARY KEY AUTOINCREMENT, query_hash TEXT NOT NULL,
          result_count INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_research_search_audit_created ON research_search_audit(created_at DESC);
        CREATE TABLE IF NOT EXISTS research_sources (
          id TEXT PRIMARY KEY, url TEXT NOT NULL, title TEXT, content_type TEXT,
          extracted_text TEXT, status TEXT NOT NULL, error TEXT,
          fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
          project TEXT NOT NULL DEFAULT 'default', published_at TEXT
        );
        CREATE TABLE IF NOT EXISTS research_claims (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, source_id TEXT NOT NULL,
          claim_text TEXT NOT NULL, evidence_excerpt TEXT NOT NULL,
          claim_type TEXT, confidence REAL NOT NULL DEFAULT 0.5,
          claim_index INTEGER NOT NULL DEFAULT 0,
          evidence_validated INTEGER NOT NULL DEFAULT 0,
          review_status TEXT NOT NULL DEFAULT 'needs_review', review_note TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(run_id) REFERENCES research_runs(id),
          FOREIGN KEY(source_id) REFERENCES research_sources(id)
        );
        CREATE INDEX IF NOT EXISTS idx_research_claims_run ON research_claims(run_id, created_at);
        CREATE TABLE IF NOT EXISTS research_relations (
          id TEXT PRIMARY KEY, run_id TEXT NOT NULL, claim_a TEXT NOT NULL,
          claim_b TEXT NOT NULL, relation TEXT NOT NULL, rationale TEXT,
          requires_human_review INTEGER NOT NULL DEFAULT 1,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(run_id) REFERENCES research_runs(id),
          FOREIGN KEY(claim_a) REFERENCES research_claims(id),
          FOREIGN KEY(claim_b) REFERENCES research_claims(id)
        );
        CREATE INDEX IF NOT EXISTS idx_research_relations_run ON research_relations(run_id);
        CREATE TABLE IF NOT EXISTS tool_requests (
          id TEXT PRIMARY KEY, tool TEXT NOT NULL, path TEXT NOT NULL, content TEXT,
          status TEXT NOT NULL, result TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS tool_audit (
          id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT, action TEXT NOT NULL,
          path TEXT, status TEXT NOT NULL, detail TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS repair_proposals (
          id TEXT PRIMARY KEY, path TEXT NOT NULL, proposed_content TEXT NOT NULL,
          original_sha256 TEXT NOT NULL, original_size INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending_approval', summary TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS build_test_runs (
          id TEXT PRIMARY KEY, project_path TEXT NOT NULL, status TEXT NOT NULL,
          result_json TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS workspace_snapshots (
          id TEXT PRIMARY KEY, project_path TEXT NOT NULL, manifest_json TEXT NOT NULL,
          file_count INTEGER NOT NULL, total_bytes INTEGER NOT NULL,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_workspace_snapshots_created ON workspace_snapshots(created_at DESC);
        CREATE TABLE IF NOT EXISTS snapshot_restore_requests (
          id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL, project_path TEXT NOT NULL,
          expected_state_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending_approval',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS tasks (
          id TEXT PRIMARY KEY, prompt TEXT NOT NULL, category TEXT NOT NULL, status TEXT NOT NULL,
          selected_model TEXT, result TEXT, error TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        # Additive model-catalogue migrations preserve previously discovered models.
        model_columns = {row[1] for row in c.execute("PRAGMA table_info(models)").fetchall()}
        for column, declaration in (("pricing_json", "TEXT NOT NULL DEFAULT '{}'"),
                                    ("verified_free", "INTEGER NOT NULL DEFAULT 0"),
                                    ("tool_calling_hint", "INTEGER NOT NULL DEFAULT 0"),
                                    ("tool_calling_status", "TEXT NOT NULL DEFAULT 'unknown'"),
                                    ("tool_calling_checked_at", "TEXT"),
                                    ("context_length", "INTEGER")):
            if column not in model_columns:
                c.execute(f"ALTER TABLE models ADD COLUMN {column} {declaration}")
        # Additive migrations preserve existing data from earlier starter versions.
        for table in ("council_runs", "workflows", "research_runs"):
            columns = {row[1] for row in c.execute(f"PRAGMA table_info({table})").fetchall()}
            if "project" not in columns:
                c.execute(f"ALTER TABLE {table} ADD COLUMN project TEXT NOT NULL DEFAULT 'default'")
        source_columns = {row[1] for row in c.execute("PRAGMA table_info(research_sources)").fetchall()}
        if "project" not in source_columns:
            c.execute("ALTER TABLE research_sources ADD COLUMN project TEXT NOT NULL DEFAULT 'default'")
        if "published_at" not in source_columns:
            c.execute("ALTER TABLE research_sources ADD COLUMN published_at TEXT")
        claim_columns = {row[1] for row in c.execute("PRAGMA table_info(research_claims)").fetchall()}
        if "claim_index" not in claim_columns:
            c.execute("ALTER TABLE research_claims ADD COLUMN claim_index INTEGER NOT NULL DEFAULT 0")
        # Upgrade legacy model-only performance rows to provider-scoped learning.
        # Legacy aggregates are retained as provider_id=0 and used only as fallback priors.
        performance_columns = {row[1] for row in c.execute("PRAGMA table_info(agent_performance)").fetchall()}
        if "provider_id" not in performance_columns:
            c.execute("ALTER TABLE agent_performance RENAME TO agent_performance_legacy")
            c.execute("""CREATE TABLE agent_performance (
                provider_id INTEGER NOT NULL DEFAULT 0, model_id TEXT NOT NULL, category TEXT NOT NULL,
                completed_count INTEGER NOT NULL DEFAULT 0, failed_count INTEGER NOT NULL DEFAULT 0,
                quality_total REAL NOT NULL DEFAULT 0, quality_count INTEGER NOT NULL DEFAULT 0,
                user_rating_total REAL NOT NULL DEFAULT 0, user_rating_count INTEGER NOT NULL DEFAULT 0,
                avg_duration_ms INTEGER NOT NULL DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(provider_id,model_id,category))""")
            c.execute("""INSERT INTO agent_performance
                (provider_id,model_id,category,completed_count,failed_count,quality_total,quality_count,avg_duration_ms,updated_at)
                SELECT 0,model_id,category,completed_count,failed_count,quality_total,quality_count,avg_duration_ms,updated_at
                FROM agent_performance_legacy""")
            c.execute("DROP TABLE agent_performance_legacy")
        performance_columns = {row[1] for row in c.execute("PRAGMA table_info(agent_performance)").fetchall()}
        if "user_rating_total" not in performance_columns:
            c.execute("ALTER TABLE agent_performance ADD COLUMN user_rating_total REAL NOT NULL DEFAULT 0")
        if "user_rating_count" not in performance_columns:
            c.execute("ALTER TABLE agent_performance ADD COLUMN user_rating_count INTEGER NOT NULL DEFAULT 0")
        team_context_columns = {row[1] for row in c.execute("PRAGMA table_info(team_shared_context)").fetchall()}
        if "task_key" not in team_context_columns:
            c.execute("ALTER TABLE team_shared_context ADD COLUMN task_key TEXT")
        task_columns = {row[1] for row in c.execute("PRAGMA table_info(orchestrator_tasks)").fetchall()}
        if "assigned_provider_id" not in task_columns:
            c.execute("ALTER TABLE orchestrator_tasks ADD COLUMN assigned_provider_id INTEGER")
        c.execute("CREATE INDEX IF NOT EXISTS idx_agent_performance_rank ON agent_performance(category,updated_at DESC)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_research_sources_project ON research_sources(project, fetched_at DESC)")
