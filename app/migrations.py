"""
Phase 3: Lightweight migration system.
Replaces fragile manual ALTER TABLE calls with versioned, tracked migrations.
"""
import logging

logger = logging.getLogger('devpm.migrations')

MIGRATIONS = [
    {
        'version': '001_initial_settings',
        'description': 'Initial app_settings columns',
        'sql': [
            "ALTER TABLE app_settings ADD COLUMN github_auto_sync BOOLEAN DEFAULT 0",
            "ALTER TABLE app_settings ADD COLUMN github_sync_interval VARCHAR(10) DEFAULT '15'",
            "ALTER TABLE app_settings ADD COLUMN github_auto_import_issues BOOLEAN DEFAULT 0",
            "ALTER TABLE app_settings ADD COLUMN github_auto_close_tasks BOOLEAN DEFAULT 0",
            "ALTER TABLE app_settings ADD COLUMN github_token_valid BOOLEAN DEFAULT 1",
            "ALTER TABLE app_settings ADD COLUMN github_last_sync DATETIME",
            "ALTER TABLE app_settings ADD COLUMN github_last_error VARCHAR(500)",
            "ALTER TABLE app_settings ADD COLUMN workspace_name VARCHAR(100) DEFAULT 'DevPM'",
            "ALTER TABLE app_settings ADD COLUMN theme VARCHAR(20) DEFAULT 'dark'",
            "ALTER TABLE app_settings ADD COLUMN default_layout VARCHAR(20) DEFAULT 'list'",
            "ALTER TABLE app_settings ADD COLUMN compact_mode BOOLEAN DEFAULT 0",
            "ALTER TABLE app_settings ADD COLUMN accent_color VARCHAR(20) DEFAULT '#6c63ff'",
            "ALTER TABLE app_settings ADD COLUMN default_task_priority VARCHAR(20) DEFAULT 'medium'",
            "ALTER TABLE app_settings ADD COLUMN default_project_status VARCHAR(30) DEFAULT 'planning'",
            "ALTER TABLE app_settings ADD COLUMN auto_archive_completed BOOLEAN DEFAULT 0",
            "ALTER TABLE app_settings ADD COLUMN show_completed_tasks BOOLEAN DEFAULT 1",
            "ALTER TABLE app_settings ADD COLUMN default_template VARCHAR(100) DEFAULT ''",
            "ALTER TABLE app_settings ADD COLUMN activity_logging BOOLEAN DEFAULT 1",
            "ALTER TABLE app_settings ADD COLUMN work_hours_per_day INTEGER DEFAULT 8",
            "ALTER TABLE app_settings ADD COLUMN week_starts_on VARCHAR(10) DEFAULT 'monday'",
            "ALTER TABLE app_settings ADD COLUMN timer_reminder BOOLEAN DEFAULT 0",
            "ALTER TABLE app_settings ADD COLUMN idle_reminder BOOLEAN DEFAULT 0",
            "ALTER TABLE app_settings ADD COLUMN pomodoro_duration INTEGER DEFAULT 25",
            "ALTER TABLE app_settings ADD COLUMN short_break_duration INTEGER DEFAULT 5",
            "ALTER TABLE app_settings ADD COLUMN long_break_duration INTEGER DEFAULT 15",
        ]
    },
    {
        'version': '002_phase2_milestone_system',
        'description': 'Milestone model and task milestone_id',
        'sql': [
            """CREATE TABLE IF NOT EXISTS milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id),
                title VARCHAR(200) NOT NULL,
                description TEXT DEFAULT '',
                due_date DATETIME,
                status VARCHAR(20) DEFAULT 'planned',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                completed_at DATETIME
            )""",
            "ALTER TABLE tasks ADD COLUMN milestone_id INTEGER REFERENCES milestones(id)",
            "ALTER TABLE tasks ADD COLUMN is_today BOOLEAN DEFAULT 0",
            "ALTER TABLE tasks ADD COLUMN github_issue_number INTEGER",
            "ALTER TABLE tasks ADD COLUMN github_issue_url VARCHAR(300)",
        ]
    },
    {
        'version': '003_phase2_prompt_improvements',
        'description': 'Prompt use_count, last_used_at, project_type_hint',
        'sql': [
            "ALTER TABLE prompts ADD COLUMN use_count INTEGER DEFAULT 0",
            "ALTER TABLE prompts ADD COLUMN last_used_at DATETIME",
            "ALTER TABLE prompts ADD COLUMN project_type_hint VARCHAR(200) DEFAULT ''",
        ]
    },
    {
        'version': '004_phase2_time_tracking',
        'description': 'TimeEntry pomodoro fields',
        'sql': [
            "ALTER TABLE time_entries ADD COLUMN is_pomodoro BOOLEAN DEFAULT 0",
            "ALTER TABLE time_entries ADD COLUMN pomodoro_session INTEGER",
        ]
    },
    {
        'version': '005_phase3_operational_logs',
        'description': 'Internal operational event log',
        'sql': [
            """CREATE TABLE IF NOT EXISTS operational_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category VARCHAR(50) NOT NULL,
                event_type VARCHAR(100) NOT NULL,
                message VARCHAR(500) NOT NULL,
                detail TEXT DEFAULT '',
                level VARCHAR(10) DEFAULT 'info',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""",
        ]
    },
    {
        'version': '006_phase3_project_sync_timestamp',
        'description': 'Per-project GitHub sync timestamp on projects table',
        'sql': [
            "ALTER TABLE projects ADD COLUMN github_synced_at DATETIME",
        ]
    },
]


def run_migrations(db):
    """Run all pending migrations in order."""
    from app.models import SchemaVersion

    applied = {sv.version for sv in SchemaVersion.query.all()}

    for migration in MIGRATIONS:
        version = migration['version']
        if version in applied:
            continue

        logger.info(f'[Migration] Applying {version}: {migration["description"]}')
        for sql in migration['sql']:
            try:
                db.session.execute(db.text(sql))
                db.session.commit()
            except Exception as e:
                db.session.rollback()
                err = str(e).lower()
                if 'already exists' in err or 'duplicate column' in err:
                    pass
                else:
                    logger.warning(f'[Migration] {version} — non-fatal: {e}')

        sv = SchemaVersion(version=version, description=migration['description'])
        db.session.add(sv)
        try:
            db.session.commit()
            logger.info(f'[Migration] Applied {version}')
        except Exception as e:
            db.session.rollback()
            logger.error(f'[Migration] Failed to record {version}: {e}')
