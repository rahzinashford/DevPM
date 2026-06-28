from flask import Blueprint, request, jsonify, redirect, url_for, flash
from app import db
from app.models import Task, Project, ActivityLog, AppSettings
from app.utils.activity import log_activity
from datetime import datetime

tasks_bp = Blueprint('tasks', __name__, url_prefix='/tasks')


@tasks_bp.route('/create', methods=['POST'])
def create():
    project_id = request.form.get('project_id', type=int)
    title = request.form.get('title', '').strip()

    if not title or not project_id:
        flash('Task title and project are required.', 'error')
        return redirect(url_for('projects.detail', project_id=project_id))

    project = Project.query.get(project_id)
    if not project:
        flash('Project not found.', 'error')
        return redirect(url_for('projects.index'))

    s = AppSettings.get()

    due_date = None
    try:
        if request.form.get('due_date'):
            due_date = datetime.strptime(request.form.get('due_date'), '%Y-%m-%d')
    except ValueError:
        pass

    milestone_id = request.form.get('milestone_id', type=int)

    task = Task(
        project_id=project_id,
        title=title,
        description=request.form.get('description', ''),
        status=request.form.get('status', 'todo'),
        priority=request.form.get('priority', s.default_task_priority or 'medium'),
        due_date=due_date,
        milestone_id=milestone_id if milestone_id else None,
        is_today=bool(request.form.get('is_today')),
    )
    db.session.add(task)
    log_activity(project_id, 'task_created', f'Added task: {title}')
    db.session.commit()

    flash('Task added!', 'success')
    return redirect(url_for('projects.detail', project_id=project_id))


@tasks_bp.route('/<int:task_id>/toggle', methods=['POST'])
def toggle(task_id):
    task = Task.query.get_or_404(task_id)
    task.status = 'done' if task.status != 'done' else 'todo'
    task.updated_at = datetime.utcnow()

    action = 'task_completed' if task.status == 'done' else 'task_updated'
    detail = f'{"Completed" if task.status == "done" else "Reopened"}: {task.title}'
    log_activity(task.project_id, action, detail)
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'status': task.status, 'task_id': task.id})

    return redirect(url_for('projects.detail', project_id=task.project_id))


@tasks_bp.route('/<int:task_id>/edit', methods=['POST'])
def edit(task_id):
    task = Task.query.get_or_404(task_id)

    task.title = request.form.get('title', task.title).strip()
    task.description = request.form.get('description', task.description)
    new_status = request.form.get('status', task.status)
    valid_statuses = ['todo', 'in_progress', 'blocked', 'done']
    if new_status in valid_statuses:
        task.status = new_status
    task.priority = request.form.get('priority', task.priority)
    task.updated_at = datetime.utcnow()
    if request.form.get('milestone_id') == '':
        task.milestone_id = None
    elif request.form.get('milestone_id'):
        task.milestone_id = int(request.form.get('milestone_id'))

    try:
        if request.form.get('due_date'):
            task.due_date = datetime.strptime(request.form.get('due_date'), '%Y-%m-%d')
        else:
            task.due_date = None
    except ValueError:
        pass

    log_activity(task.project_id, 'task_updated', f'Updated task: {task.title}')
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({
            'success': True,
            'task': {
                'id': task.id,
                'title': task.title,
                'description': task.description or '',
                'status': task.status,
                'priority': task.priority,
                'due_date': task.due_date.strftime('%Y-%m-%d') if task.due_date else '',
                'is_overdue': task.is_overdue,
            }
        })
    return redirect(url_for('projects.detail', project_id=task.project_id))


@tasks_bp.route('/<int:task_id>/delete', methods=['POST'])
def delete(task_id):
    task = Task.query.get_or_404(task_id)
    project_id = task.project_id

    log_activity(project_id, 'task_deleted', f'Deleted task: {task.title}')
    db.session.delete(task)
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'success': True})
    return redirect(url_for('projects.detail', project_id=project_id))
