from flask import Blueprint, jsonify, request
from app import db
from app.models import Project, Task, ActivityLog, AppSettings, Prompt, TimeEntry
from app.utils.activity import log_activity
from datetime import datetime

api_bp = Blueprint('api', __name__)


@api_bp.route('/projects/<int:project_id>/progress', methods=['POST'])
def update_progress(project_id):
    project = Project.query.get_or_404(project_id)
    data = request.get_json()
    progress = max(0, min(100, int(data.get('progress', project.progress))))
    project.progress = progress
    project.updated_at = datetime.utcnow()
    log_activity(project_id, 'project_updated', f'Updated progress to {progress}%')
    db.session.commit()
    return jsonify({'success': True, 'progress': progress})


@api_bp.route('/projects/<int:project_id>/status', methods=['POST'])
def update_status(project_id):
    project = Project.query.get_or_404(project_id)
    data = request.get_json()
    status = data.get('status', project.status)
    valid = ['planning', 'building', 'testing', 'deployed', 'paused', 'completed']
    if status not in valid:
        return jsonify({'success': False, 'error': 'Invalid status'}), 400

    project.status = status
    project.updated_at = datetime.utcnow()
    log_activity(project_id, 'project_updated', f'Status changed to {status}')

    # Auto-archive when completed
    s = AppSettings.query.first()
    auto_archived = False
    if status == 'completed' and s and s.auto_archive_completed and not project.archived:
        project.archived = True
        log_activity(project_id, 'project_archived', f'Auto-archived on completion: {project.title}')
        auto_archived = True

    db.session.commit()
    return jsonify({'success': True, 'status': status, 'auto_archived': auto_archived})


@api_bp.route('/tasks/<int:task_id>/toggle', methods=['POST'])
def toggle_task(task_id):
    task = Task.query.get_or_404(task_id)
    task.status = 'done' if task.status != 'done' else 'todo'
    task.updated_at = datetime.utcnow()

    action = 'task_completed' if task.status == 'done' else 'task_updated'
    detail = f'{"Completed" if task.status == "done" else "Reopened"}: {task.title}'
    log_activity(task.project_id, action, detail)
    db.session.commit()
    return jsonify({'success': True, 'status': task.status, 'task_id': task.id})


@api_bp.route('/stats')
def stats():
    projects = Project.query.filter_by(archived=False).all()
    tasks = Task.query.all()

    return jsonify({
        'projects': {
            'total': len(projects),
            'by_status': {s: sum(1 for p in projects if p.status == s)
                          for s in ['planning', 'building', 'testing', 'deployed', 'paused', 'completed']},
        },
        'tasks': {
            'total': len(tasks),
            'done': sum(1 for t in tasks if t.status == 'done'),
            'pending': sum(1 for t in tasks if t.status != 'done'),
        }
    })


@api_bp.route('/tasks/<int:task_id>', methods=['GET'])
def get_task(task_id):
    task = Task.query.get_or_404(task_id)
    return jsonify({
        'id': task.id,
        'title': task.title,
        'description': task.description or '',
        'status': task.status,
        'priority': task.priority,
        'due_date': task.due_date.strftime('%Y-%m-%d') if task.due_date else '',
        'project_id': task.project_id,
        'is_overdue': task.is_overdue,
    })


@api_bp.route('/tasks/<int:task_id>/move', methods=['POST'])
def move_task(task_id):
    task = Task.query.get_or_404(task_id)
    data = request.get_json()
    new_status = data.get('status')
    valid = ['todo', 'in_progress', 'blocked', 'done']
    if new_status not in valid:
        return jsonify({'success': False, 'error': 'Invalid status'}), 400
    task.status = new_status
    task.updated_at = datetime.utcnow()
    label_map = {'todo': 'To Do', 'in_progress': 'In Progress', 'done': 'Done'}
    action = 'task_completed' if new_status == 'done' else 'task_updated'
    log_activity(task.project_id, action, f'Moved "{task.title}" → {label_map[new_status]}')
    db.session.commit()
    return jsonify({'success': True, 'task_id': task.id, 'status': task.status})


@api_bp.route('/command-data')
def command_data():
    projects = Project.query.filter_by(archived=False).order_by(Project.updated_at.desc()).all()
    open_tasks = Task.query.filter(Task.status != 'done').order_by(Task.updated_at.desc()).limit(60).all()

    priority_order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}

    notes = []
    for p in projects:
        if p.notes and p.notes.strip():
            notes.append({
                'project_id': p.id,
                'project_title': p.title,
                'snippet': p.notes.strip()[:300],
            })

    sorted_tasks = sorted(open_tasks, key=lambda t: priority_order.get(t.priority, 9))

    return jsonify({
        'projects': [
            {
                'id': p.id,
                'title': p.title,
                'status': p.status,
                'url': f'/projects/{p.id}',
                'type': p.project_type or '',
            } for p in projects
        ],
        'tasks': [
            {
                'id': t.id,
                'title': t.title,
                'project_id': t.project_id,
                'project_title': t.project.title if t.project else '',
                'status': t.status,
                'priority': t.priority,
                'is_overdue': t.is_overdue,
            } for t in sorted_tasks
        ],
        'all_tasks': [
            {
                'id': t.id,
                'title': t.title,
                'project_id': t.project_id,
                'project_title': t.project.title if t.project else '',
                'status': t.status,
                'priority': t.priority,
            } for t in sorted_tasks
        ],
        'notes': notes,
    })


@api_bp.route('/quick-task', methods=['POST'])
def quick_task():
    data = request.get_json()
    project_id = data.get('project_id')
    title = (data.get('title') or '').strip()
    is_milestone = bool(data.get('is_milestone', False))

    if not title or not project_id:
        return jsonify({'success': False, 'error': 'Title and project required'}), 400

    Project.query.get_or_404(project_id)

    s = AppSettings.query.first()
    default_priority = (s.default_task_priority if s else None) or 'medium'
    priority = data.get('priority', default_priority)

    task = Task(
        project_id=project_id,
        title=('⚑ ' + title) if is_milestone else title,
        status='todo',
        priority='critical' if is_milestone else priority,
    )
    db.session.add(task)

    kind = 'milestone' if is_milestone else 'task'
    log_activity(project_id, 'task_created', f'Added {kind}: {title}')
    db.session.commit()

    return jsonify({'success': True, 'task_id': task.id, 'project_id': project_id})


@api_bp.route('/notes/<int:project_id>', methods=['POST'])
def save_notes(project_id):
    project = Project.query.get_or_404(project_id)
    data = request.get_json()
    project.notes = data.get('notes', project.notes)
    project.updated_at = datetime.utcnow()
    log_activity(project_id, 'note_added', 'Notes updated')
    db.session.commit()
    return jsonify({'success': True})


@api_bp.route('/prompts/<int:prompt_id>', methods=['GET'])
def get_prompt(prompt_id):
    prompt = Prompt.query.get_or_404(prompt_id)
    return jsonify({
        'id': prompt.id,
        'title': prompt.title,
        'category': prompt.category,
        'description': prompt.description or '',
        'content': prompt.content,
        'tags': prompt.tags or '',
        'is_favorite': prompt.is_favorite,
        'is_builtin': prompt.is_builtin,
        'use_count': prompt.use_count or 0,
    })


@api_bp.route('/tasks/<int:task_id>/pin-today', methods=['POST'])
def pin_task_today(task_id):
    """Toggle is_today flag on a task (Focus Mode pinning)."""
    from app.models import Task
    task = Task.query.get_or_404(task_id)
    task.is_today = not task.is_today
    db.session.commit()
    return jsonify({'success': True, 'is_today': task.is_today})


@api_bp.route('/pomodoro/log', methods=['POST'])
def log_pomodoro():
    """Log a completed Pomodoro session as a time entry."""
    data = request.get_json() or {}
    project_id = data.get('project_id')
    if not project_id:
        return jsonify({'success': False, 'error': 'project_id required'}), 400

    Project.query.get_or_404(project_id)

    duration_seconds = data.get('duration_seconds', 25 * 60)
    session_number = data.get('session_number', 1)
    note = data.get('note', 'Pomodoro session')

    now = datetime.utcnow()
    from datetime import timedelta
    started_at = now - timedelta(seconds=duration_seconds)

    entry = TimeEntry(
        project_id=project_id,
        task_id=data.get('task_id'),
        started_at=started_at,
        ended_at=now,
        duration_seconds=duration_seconds,
        note=note,
        is_pomodoro=True,
        pomodoro_session=session_number,
    )
    db.session.add(entry)
    log_activity(project_id, 'time_logged', f'Pomodoro session {session_number} — {duration_seconds // 60}min')
    db.session.commit()
    return jsonify({'success': True, 'entry_id': entry.id})
