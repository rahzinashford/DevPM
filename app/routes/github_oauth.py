import os
import json
import requests as http
from flask import Blueprint, redirect, request, url_for, jsonify, flash
from app import db
from app.models import AppSettings, Project, GitHubCache
from datetime import datetime, timedelta

github_bp = Blueprint('github', __name__)

CACHE_TTL_MINUTES = 15


def _get_oauth_credentials():
    try:
        import github_config
        client_id = github_config.GITHUB_CLIENT_ID or os.environ.get('GITHUB_CLIENT_ID', '')
        client_secret = github_config.GITHUB_CLIENT_SECRET or os.environ.get('GITHUB_CLIENT_SECRET', '')
    except ImportError:
        client_id = os.environ.get('GITHUB_CLIENT_ID', '')
        client_secret = os.environ.get('GITHUB_CLIENT_SECRET', '')
    return client_id, client_secret


@github_bp.route('/auth/github')
def connect():
    client_id, client_secret = _get_oauth_credentials()
    if not client_id or not client_secret:
        flash('GitHub OAuth is not set up yet. Open github_config.py and fill in your GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET.', 'error')
        return redirect(url_for('main.dashboard'))
    return redirect(
        f'https://github.com/login/oauth/authorize'
        f'?client_id={client_id}'
        f'&scope=read:user,repo'
        f'&state=devpm'
    )


@github_bp.route('/auth/github/callback')
def callback():
    code = request.args.get('code')
    if not code:
        flash('GitHub connection failed — no code received.', 'error')
        return redirect(url_for('main.dashboard'))

    client_id, client_secret = _get_oauth_credentials()

    try:
        resp = http.post(
            'https://github.com/login/oauth/access_token',
            json={
                'client_id': client_id,
                'client_secret': client_secret,
                'code': code,
            },
            headers={'Accept': 'application/json'},
            timeout=10,
        )
        data = resp.json()
    except Exception:
        flash('GitHub connection failed — could not reach GitHub.', 'error')
        return redirect(url_for('main.dashboard'))

    token = data.get('access_token')
    if not token:
        flash('GitHub connection failed — authorization denied.', 'error')
        return redirect(url_for('main.dashboard'))

    try:
        user_resp = http.get(
            'https://api.github.com/user',
            headers={
                'Authorization': f'token {token}',
                'Accept': 'application/vnd.github.v3+json',
            },
            timeout=10,
        )
        github_user = user_resp.json()
    except Exception:
        flash('GitHub connected but could not fetch your username.', 'error')
        return redirect(url_for('main.dashboard'))

    settings = AppSettings.get()
    settings.github_access_token = token
    settings.github_username = github_user.get('login')
    settings.github_connected_at = datetime.utcnow()
    settings.github_token_valid = True
    settings.github_last_error = None
    db.session.commit()

    flash(f'GitHub connected as @{settings.github_username}!', 'success')
    return redirect(url_for('main.dashboard'))


@github_bp.route('/auth/github/disconnect', methods=['POST'])
def disconnect():
    settings = AppSettings.get()
    settings.github_access_token = None
    settings.github_username = None
    settings.github_connected_at = None
    settings.github_token_valid = True
    settings.github_last_error = None
    db.session.commit()
    flash('GitHub disconnected.', 'success')
    return redirect(url_for('main.dashboard'))


def _github_headers(token):
    return {
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github.v3+json',
    }


def _get_cached(project_id, data_type):
    cache = GitHubCache.query.filter_by(project_id=project_id, data_type=data_type).first()
    if not cache:
        return None, True
    age_minutes = (datetime.utcnow() - cache.fetched_at).total_seconds() / 60
    return json.loads(cache.data_json), age_minutes > CACHE_TTL_MINUTES


def _save_cache(project_id, data_type, data):
    cache = GitHubCache.query.filter_by(project_id=project_id, data_type=data_type).first()
    payload = json.dumps(data)
    if cache:
        cache.data_json = payload
        cache.fetched_at = datetime.utcnow()
    else:
        cache = GitHubCache(
            project_id=project_id,
            data_type=data_type,
            data_json=payload,
            fetched_at=datetime.utcnow(),
        )
        db.session.add(cache)
    db.session.commit()


def _mark_token_invalid(settings, error_msg='Token invalid or revoked (401). Please reconnect GitHub.'):
    """Mark the stored GitHub token as invalid and persist to DB."""
    settings.github_token_valid = False
    settings.github_last_error = error_msg
    db.session.commit()


def _fetch_repo_info(repo, token, settings=None):
    try:
        r = http.get(f'https://api.github.com/repos/{repo}', headers=_github_headers(token), timeout=10)
        if r.status_code == 401:
            if settings:
                _mark_token_invalid(settings)
            return None
        if r.status_code != 200:
            return None
        data = r.json()
        rel_r = http.get(f'https://api.github.com/repos/{repo}/releases/latest', headers=_github_headers(token), timeout=10)
        data['_latest_release'] = rel_r.json() if rel_r.status_code == 200 else None
        return data
    except Exception:
        return None


def _fetch_commits(repo, token, settings=None):
    try:
        r = http.get(
            f'https://api.github.com/repos/{repo}/commits?per_page=10',
            headers=_github_headers(token),
            timeout=10,
        )
        if r.status_code == 401:
            if settings:
                _mark_token_invalid(settings)
            return None
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


@github_bp.route('/app/github/project/<int:project_id>')
def project_data(project_id):
    settings = AppSettings.get()
    project = Project.query.get_or_404(project_id)

    if not project.github_repo:
        return jsonify({'error': 'no_repo'})
    if not settings.github_access_token:
        return jsonify({'error': 'no_token'})
    if settings.github_token_valid is False:
        return jsonify({'error': 'token_invalid'})

    token = settings.github_access_token
    repo = project.github_repo

    repo_info, repo_stale = _get_cached(project_id, 'repo_info')
    commits, commits_stale = _get_cached(project_id, 'commits')

    if repo_stale or repo_info is None:
        repo_info = _fetch_repo_info(repo, token, settings)
        if repo_info:
            _save_cache(project_id, 'repo_info', repo_info)

    if commits_stale or commits is None:
        commits = _fetch_commits(repo, token, settings)
        if commits:
            _save_cache(project_id, 'commits', commits)

    return jsonify({'repo': repo_info, 'commits': commits})


@github_bp.route('/app/github/project/<int:project_id>/contents')
def project_contents(project_id):
    settings = AppSettings.get()
    project = Project.query.get_or_404(project_id)

    if not project.github_repo:
        return jsonify({'error': 'no_repo'})
    if not settings.github_access_token:
        return jsonify({'error': 'no_token'})

    if settings.github_token_valid is False:
        return jsonify({'error': 'token_invalid'})

    path = request.args.get('path', '').strip('/')
    cache_key = f'contents:/{path}'
    token = settings.github_access_token
    repo = project.github_repo

    cached, is_stale = _get_cached(project_id, cache_key)
    if not is_stale and cached is not None:
        return jsonify({'items': cached, 'path': path, 'cached': True})

    try:
        api_path = f'https://api.github.com/repos/{repo}/contents/{path}'
        r = http.get(api_path, headers=_github_headers(token), timeout=10)
        if r.status_code == 401:
            _mark_token_invalid(settings)
            return jsonify({'error': 'token_invalid'})
        if r.status_code == 200:
            raw = r.json()
            if isinstance(raw, list):
                items = sorted(
                    [{'name': f['name'], 'type': f['type'], 'size': f.get('size', 0),
                      'path': f['path'], 'download_url': f.get('download_url')} for f in raw],
                    key=lambda x: (0 if x['type'] == 'dir' else 1, x['name'].lower()),
                )
                _save_cache(project_id, cache_key, items)
                return jsonify({'items': items, 'path': path})
            else:
                return jsonify({'error': 'not_a_directory'})
        elif r.status_code == 404:
            return jsonify({'error': 'not_found'})
        else:
            return jsonify({'error': 'github_error', 'status': r.status_code})
    except Exception:
        return jsonify({'error': 'request_failed'})


@github_bp.route('/app/github/project/<int:project_id>/download')
def download_file(project_id):
    from flask import Response, stream_with_context
    settings = AppSettings.get()
    project = Project.query.get_or_404(project_id)

    if not settings.github_access_token:
        return 'Not connected to GitHub', 401
    if settings.github_token_valid is False:
        return 'GitHub token invalid — please reconnect', 401
    if not project.github_repo:
        return 'No repo linked', 400

    file_path = request.args.get('path', '').strip('/')
    filename = request.args.get('name', 'file')
    repo = project.github_repo

    if not file_path:
        return 'Missing path', 400

    try:
        meta = http.get(
            f'https://api.github.com/repos/{repo}/contents/{file_path}',
            headers=_github_headers(settings.github_access_token),
            timeout=15,
        )
        if meta.status_code == 401:
            _mark_token_invalid(settings)
            return 'GitHub token invalid — please reconnect', 401
        if meta.status_code != 200:
            return 'File not found on GitHub', 404

        data = meta.json()
        download_url = data.get('download_url')
        if not download_url:
            return 'No download URL available', 400

        file_resp = http.get(
            download_url,
            headers=_github_headers(settings.github_access_token),
            timeout=30,
            stream=True,
        )
        content_type = file_resp.headers.get('Content-Type', 'application/octet-stream')
        safe_filename = filename.replace('"', '')
        return Response(
            stream_with_context(file_resp.iter_content(chunk_size=8192)),
            headers={
                'Content-Disposition': f'attachment; filename="{safe_filename}"',
                'Content-Type': content_type,
            },
        )
    except Exception:
        return 'Download failed', 500


def _fetch_issues(repo, token, settings=None):
    """Fetch open issues and PRs (GitHub issues API returns both)."""
    try:
        r = http.get(
            f'https://api.github.com/repos/{repo}/issues?state=open&per_page=30',
            headers=_github_headers(token),
            timeout=10,
        )
        if r.status_code == 401:
            if settings:
                _mark_token_invalid(settings)
            return None
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


@github_bp.route('/app/github/project/<int:project_id>/issues')
def project_issues(project_id):
    settings = AppSettings.get()
    project = Project.query.get_or_404(project_id)

    if not project.github_repo:
        return jsonify({'error': 'no_repo'})
    if not settings.github_access_token:
        return jsonify({'error': 'no_token'})
    if settings.github_token_valid is False:
        return jsonify({'error': 'token_invalid'})

    token = settings.github_access_token
    repo = project.github_repo

    cached, is_stale = _get_cached(project_id, 'issues')
    if not is_stale and cached is not None:
        return jsonify({'items': cached, 'cached': True})

    raw = _fetch_issues(repo, token, settings)
    if raw is None:
        return jsonify({'error': 'github_error'})

    items = []
    for issue in raw:
        items.append({
            'number': issue['number'],
            'title': issue['title'],
            'body': (issue.get('body') or '')[:500],
            'url': issue['html_url'],
            'is_pr': 'pull_request' in issue,
            'labels': [l['name'] for l in issue.get('labels', [])],
            'created_at': issue['created_at'],
            'user': issue['user']['login'],
        })

    _save_cache(project_id, 'issues', items)
    return jsonify({'items': items})


@github_bp.route('/app/github/project/<int:project_id>/sync-closed', methods=['POST'])
def sync_closed(project_id):
    """Check imported issue/PR tasks and mark them done if closed on GitHub."""
    import re
    from app.models import Task, ActivityLog
    from app.scheduler import get_project_lock
    settings = AppSettings.get()
    project = Project.query.get_or_404(project_id)

    if not settings.github_access_token or not project.github_repo:
        return jsonify({'error': 'not_configured'})
    if settings.github_token_valid is False:
        return jsonify({'error': 'token_invalid'})

    token = settings.github_access_token
    repo = project.github_repo
    req_headers = _github_headers(token)

    proj_lock = get_project_lock(project_id)
    if not proj_lock.acquire(blocking=False):
        return jsonify({'error': 'sync_in_progress'})

    try:
        pattern = re.compile(r'^\[(Issue|PR) #(\d+)\]')
        tasks = Task.query.filter_by(project_id=project_id).all()

        synced = []
        for task in tasks:
            if task.status == 'done':
                continue
            m = pattern.match(task.title)
            if not m:
                continue
            number = int(m.group(2))
            try:
                r = http.get(
                    f'https://api.github.com/repos/{repo}/issues/{number}',
                    headers=req_headers,
                    timeout=10,
                )
                if r.status_code == 401:
                    _mark_token_invalid(settings)
                    return jsonify({'error': 'token_invalid'})
                if r.status_code != 200:
                    continue
                gh_issue = r.json()
                if gh_issue.get('state') == 'closed':
                    task.status = 'done'
                    task.updated_at = datetime.utcnow()
                    log = ActivityLog(
                        project_id=project_id,
                        action='task_completed',
                        detail=f'Auto-closed (GitHub closed): {task.title}',
                    )
                    db.session.add(log)
                    synced.append({'task_id': task.id, 'number': number, 'title': task.title})
            except Exception:
                continue

        if synced:
            db.session.commit()

        return jsonify({'synced': synced, 'count': len(synced)})
    finally:
        proj_lock.release()


@github_bp.route('/app/github/project/<int:project_id>/import-issue', methods=['POST'])
def import_issue(project_id):
    from app.models import Task, ActivityLog
    settings = AppSettings.get()
    project = Project.query.get_or_404(project_id)

    if not settings.github_access_token or not project.github_repo:
        return jsonify({'error': 'not_configured'})

    data = request.get_json(force=True)
    number = data.get('number')
    title = data.get('title', '').strip()
    body = data.get('body', '').strip()
    url = data.get('url', '')
    is_pr = data.get('is_pr', False)

    if not title:
        return jsonify({'error': 'no_title'})

    prefix = 'PR' if is_pr else 'Issue'
    task_title = f'[{prefix} #{number}] {title}'
    description = f'GitHub: {url}'
    if body:
        description += f'\n\n{body}'

    existing = Task.query.filter_by(project_id=project_id, title=task_title).first()
    if existing:
        return jsonify({'error': 'already_imported', 'task_id': existing.id})

    task = Task(
        project_id=project_id,
        title=task_title,
        description=description,
        status='todo',
        priority='medium',
    )
    db.session.add(task)

    log = ActivityLog(
        project_id=project_id,
        action='task_created',
        detail=f'Imported from GitHub: {task_title}',
    )
    db.session.add(log)
    db.session.commit()

    return jsonify({'success': True, 'task_id': task.id})


@github_bp.route('/app/github/project/<int:project_id>/sync', methods=['POST'])
def sync_project(project_id):
    from app.scheduler import get_project_lock
    settings = AppSettings.get()
    project = Project.query.get_or_404(project_id)

    if not settings.github_access_token or not project.github_repo:
        return jsonify({'error': 'not_configured'})
    if settings.github_token_valid is False:
        return jsonify({'error': 'token_invalid'})

    proj_lock = get_project_lock(project_id)
    if not proj_lock.acquire(blocking=False):
        return jsonify({'error': 'sync_in_progress'})

    try:
        token = settings.github_access_token
        repo = project.github_repo

        repo_info = _fetch_repo_info(repo, token, settings)
        commits = _fetch_commits(repo, token, settings)

        if repo_info:
            _save_cache(project_id, 'repo_info', repo_info)
        if commits:
            _save_cache(project_id, 'commits', commits)

        # Return token_invalid if both fetches failed due to 401
        if settings.github_token_valid is False:
            return jsonify({'error': 'token_invalid'})

        return jsonify({'success': True, 'repo': repo_info, 'commits': commits})
    finally:
        proj_lock.release()
