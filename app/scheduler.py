"""
Phase 3: Improved scheduler with per-project sync timestamps,
retry/backoff handling, and operational event logging.
"""
import re
import json
import logging
import threading
import time as _time
from datetime import datetime

logger = logging.getLogger('devpm.scheduler')

_scheduler_lock = threading.Lock()
_scheduler_started = False
_project_sync_locks = {}
_project_sync_locks_mutex = threading.Lock()
_stop_event = threading.Event()

# Phase 3: global last sync time (kept for backwards compat)
_last_sync_time = None

# Phase 3: per-project retry backoff tracking
# {project_id: {'failures': int, 'next_retry': datetime}}
_project_backoff = {}
_backoff_mutex = threading.Lock()

MAX_BACKOFF_MINUTES = 60
BASE_BACKOFF_MINUTES = 2


def _get_project_lock(project_id):
    with _project_sync_locks_mutex:
        if project_id not in _project_sync_locks:
            _project_sync_locks[project_id] = threading.Lock()
        return _project_sync_locks[project_id]


get_project_lock = _get_project_lock


def _op_log(app, category, event_type, message, detail='', level='info'):
    """Phase 3: Write an operational log entry."""
    try:
        with app.app_context():
            from app import db
            from app.models import OperationalLog
            entry = OperationalLog(
                category=category,
                event_type=event_type,
                message=message,
                detail=detail,
                level=level,
            )
            db.session.add(entry)
            db.session.commit()
    except Exception as e:
        logger.error(f'[OpLog] Failed to write operational log: {e}')


def _github_headers(token):
    return {
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github.v3+json',
    }


def _should_sync(settings):
    global _last_sync_time
    if not settings.github_auto_sync:
        return False
    if not settings.github_access_token:
        return False
    if settings.github_token_valid is False:
        return False
    if _last_sync_time is None:
        return True
    try:
        interval_minutes = int(settings.github_sync_interval or '15')
    except (ValueError, TypeError):
        interval_minutes = 15
    elapsed = (datetime.utcnow() - _last_sync_time).total_seconds()
    return elapsed >= interval_minutes * 60


def _get_project_backoff(project_id):
    with _backoff_mutex:
        return _project_backoff.get(project_id, {'failures': 0, 'next_retry': None})


def _record_project_success(project_id):
    with _backoff_mutex:
        _project_backoff[project_id] = {'failures': 0, 'next_retry': None}


def _record_project_failure(project_id):
    with _backoff_mutex:
        state = _project_backoff.get(project_id, {'failures': 0, 'next_retry': None})
        failures = state['failures'] + 1
        backoff_minutes = min(BASE_BACKOFF_MINUTES * (2 ** (failures - 1)), MAX_BACKOFF_MINUTES)
        from datetime import timedelta
        next_retry = datetime.utcnow() + timedelta(minutes=backoff_minutes)
        _project_backoff[project_id] = {'failures': failures, 'next_retry': next_retry}
        logger.info(f'[Scheduler] Project {project_id} backoff: {failures} failures, next retry at {next_retry}')


def _is_project_in_backoff(project_id):
    state = _get_project_backoff(project_id)
    if state['next_retry'] and datetime.utcnow() < state['next_retry']:
        return True
    return False


def _close_tasks_from_commits(project_id, commits, db, Task, ActivityLog):
    close_pattern = re.compile(
        r'(?:closes?|fixes?|resolves?)\s+#(\d+)', re.IGNORECASE
    )
    task_pattern = re.compile(r'^\[(Issue|PR) #(\d+)\]')

    closed_numbers = set()
    for commit in (commits or []):
        message = commit.get('commit', {}).get('message', '')
        for m in close_pattern.finditer(message):
            closed_numbers.add(int(m.group(1)))

    if not closed_numbers:
        return

    tasks = Task.query.filter_by(project_id=project_id).all()
    changed = False
    for task in tasks:
        if task.status == 'done':
            continue
        m = task_pattern.match(task.title)
        if m and int(m.group(2)) in closed_numbers:
            task.status = 'done'
            task.updated_at = datetime.utcnow()
            log = ActivityLog(
                project_id=project_id,
                action='task_completed',
                detail=f'Auto-closed via commit keyword: {task.title}',
            )
            db.session.add(log)
            changed = True

    if changed:
        db.session.commit()


def _sync_closed_issues(project_id, open_issues, db, Task, ActivityLog):
    task_pattern = re.compile(r'^\[(Issue|PR) #(\d+)\]')
    open_numbers = {issue['number'] for issue in (open_issues or [])}

    tasks = Task.query.filter_by(project_id=project_id).all()
    changed = False
    for task in tasks:
        if task.status == 'done':
            continue
        m = task_pattern.match(task.title)
        if not m:
            # Also check github_issue_number field
            if task.github_issue_number and task.github_issue_number not in open_numbers:
                task.status = 'done'
                task.updated_at = datetime.utcnow()
                log = ActivityLog(
                    project_id=project_id,
                    action='task_completed',
                    detail=f'Auto-closed (issue #{task.github_issue_number} closed on GitHub): {task.title}',
                )
                db.session.add(log)
                changed = True
            continue
        number = int(m.group(2))
        if number not in open_numbers:
            task.status = 'done'
            task.updated_at = datetime.utcnow()
            log = ActivityLog(
                project_id=project_id,
                action='task_completed',
                detail=f'Auto-closed (issue closed on GitHub): {task.title}',
            )
            db.session.add(log)
            changed = True

    if changed:
        db.session.commit()


def _import_new_issues(project_id, issues, db, Task, ActivityLog):
    imported = 0
    for issue in (issues or []):
        prefix = 'PR' if 'pull_request' in issue else 'Issue'
        number = issue['number']
        title = issue['title']
        task_title = f'[{prefix} #{number}] {title}'

        existing = Task.query.filter_by(
            project_id=project_id, title=task_title
        ).first()

        # Phase 2: also check by github_issue_number to prevent duplicates
        if not existing:
            existing = Task.query.filter_by(
                project_id=project_id,
                github_issue_number=number
            ).first()

        if existing:
            continue

        body = (issue.get('body') or '')[:500]
        url = issue.get('html_url', '')
        description = f'GitHub: {url}'
        if body:
            description += f'\n\n{body}'

        task = Task(
            project_id=project_id,
            title=task_title,
            description=description,
            status='todo',
            priority='medium',
            github_issue_number=number,
            github_issue_url=url,
        )
        db.session.add(task)
        log = ActivityLog(
            project_id=project_id,
            action='task_created',
            detail=f'Auto-imported from GitHub: {task_title}',
        )
        db.session.add(log)
        imported += 1

    if imported:
        db.session.commit()

    return imported


def _sync_project(project, token, settings, http, db, Task, GitHubCache, ActivityLog, app):
    """Phase 3: Sync a single project with per-project timestamps and backoff."""
    repo = project.github_repo
    if not repo:
        return

    if _is_project_in_backoff(project.id):
        logger.debug(f'[Scheduler] Project {project.id} in backoff, skipping.')
        return

    proj_lock = _get_project_lock(project.id)
    if not proj_lock.acquire(blocking=False):
        logger.debug(f'[Scheduler] Project {project.id} sync already in progress, skipping.')
        return

    headers = _github_headers(token)

    try:
        # ── Repo info ──────────────────────────────────────────
        r = http.get(
            f'https://api.github.com/repos/{repo}',
            headers=headers, timeout=10
        )
        if r.status_code == 401:
            logger.error(f'[Scheduler] GitHub token invalid (401) for project {project.id}.')
            settings.github_token_valid = False
            settings.github_last_error = 'Token invalid or revoked (401). Please reconnect GitHub.'
            db.session.commit()
            _op_log(app, 'github', 'token_invalid', f'GitHub token invalid for project {project.id}', level='error')
            return 'token_invalid'

        if r.status_code == 200:
            cache = GitHubCache.query.filter_by(
                project_id=project.id, data_type='repo_info'
            ).first()
            if cache:
                cache.data_json = r.text
                cache.fetched_at = datetime.utcnow()
            else:
                cache = GitHubCache(
                    project_id=project.id,
                    data_type='repo_info',
                    data_json=r.text,
                )
                db.session.add(cache)

        # ── Commits ────────────────────────────────────────────
        cr = http.get(
            f'https://api.github.com/repos/{repo}/commits?per_page=10',
            headers=headers, timeout=10
        )
        if cr.status_code == 401:
            settings.github_token_valid = False
            settings.github_last_error = 'Token invalid or revoked (401). Please reconnect GitHub.'
            db.session.commit()
            return 'token_invalid'

        if cr.status_code == 200:
            commits_data = cr.json()
            commits_json = json.dumps(commits_data)
            cc = GitHubCache.query.filter_by(
                project_id=project.id, data_type='commits'
            ).first()
            if cc:
                cc.data_json = commits_json
                cc.fetched_at = datetime.utcnow()
            else:
                cc = GitHubCache(
                    project_id=project.id,
                    data_type='commits',
                    data_json=commits_json,
                )
                db.session.add(cc)
            db.session.commit()

            if settings.github_auto_close_tasks:
                _close_tasks_from_commits(
                    project.id, commits_data, db, Task, ActivityLog
                )
        else:
            db.session.commit()

        # ── Issues ─────────────────────────────────────────────
        imported_count = 0
        if settings.github_auto_import_issues:
            ir = http.get(
                f'https://api.github.com/repos/{repo}/issues?state=open&per_page=30',
                headers=headers, timeout=10
            )
            if ir.status_code == 401:
                settings.github_token_valid = False
                settings.github_last_error = 'Token invalid or revoked (401). Please reconnect GitHub.'
                db.session.commit()
                return 'token_invalid'
            if ir.status_code == 200:
                issues_data = ir.json()
                imported_count = _import_new_issues(project.id, issues_data, db, Task, ActivityLog)
                _sync_closed_issues(project.id, issues_data, db, Task, ActivityLog)

        # Phase 3: Update per-project sync timestamp
        project.github_synced_at = datetime.utcnow()
        db.session.commit()

        _record_project_success(project.id)

        log_detail = f'Repo: {repo}'
        if imported_count:
            log_detail += f', imported {imported_count} issues'
        _op_log(app, 'github', 'sync_success', f'Synced project {project.id} ({repo})', detail=log_detail)

    except Exception as e:
        _record_project_failure(project.id)
        logger.error(
            f'[Scheduler] Sync failed for project {project.id} ({repo}): {e}',
            exc_info=True
        )
        _op_log(app, 'github', 'sync_failed',
                f'Sync failed for project {project.id} ({repo}): {e}',
                level='error')
        try:
            db.session.rollback()
        except Exception:
            pass
    finally:
        proj_lock.release()


def _run_sync_jobs(app):
    global _last_sync_time
    import requests as http

    with app.app_context():
        from app import db
        from app.models import AppSettings, Project, Task, GitHubCache, ActivityLog

        settings = AppSettings.get()
        if not settings.github_access_token:
            return
        if settings.github_token_valid is False:
            logger.warning('[Scheduler] Skipping sync — GitHub token is marked invalid.')
            return

        token = settings.github_access_token
        projects = Project.query.filter_by(archived=False).all()

        _op_log(app, 'github', 'sync_started', f'Starting GitHub sync for {len(projects)} projects')

        sync_had_error = False
        for project in projects:
            if not project.github_repo:
                continue
            result = _sync_project(
                project, token, settings, http, db, Task, GitHubCache, ActivityLog, app
            )
            if result == 'token_invalid':
                sync_had_error = True
                break

        # Update global last sync time
        _last_sync_time = datetime.utcnow()
        try:
            settings = AppSettings.get()
            settings.github_last_sync = _last_sync_time
            if not sync_had_error:
                settings.github_last_error = None
            db.session.commit()
        except Exception as e:
            logger.error(f'[Scheduler] Failed to update last_sync timestamp: {e}')


def _scheduler_loop(app):
    while not _stop_event.wait(timeout=60):
        try:
            with app.app_context():
                from app.models import AppSettings
                settings = AppSettings.get()
                if _should_sync(settings):
                    _run_sync_jobs(app)
        except Exception as e:
            logger.error(f'[Scheduler] Unexpected error in scheduler loop: {e}', exc_info=True)


def start_scheduler(app):
    global _scheduler_started
    with _scheduler_lock:
        if _scheduler_started:
            logger.debug('[Scheduler] Scheduler already running — skipping duplicate start.')
            return
        _stop_event.clear()
        t = threading.Thread(target=_scheduler_loop, args=(app,), daemon=True)
        t.name = 'devpm-github-sync'
        t.start()
        _scheduler_started = True
        logger.info('[Scheduler] GitHub sync scheduler started.')
