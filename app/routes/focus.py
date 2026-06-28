from flask import Blueprint, render_template, request, jsonify, redirect, url_for
from app import db
from app.models import Task, Project, TimeEntry
from datetime import datetime, date

focus_bp = Blueprint('focus', __name__, url_prefix='/focus')


@focus_bp.route('/')
def index():
    today = datetime.utcnow().date()
    project_id = request.args.get('project_id', type=int)

    projects = Project.query.filter_by(archived=False).order_by(Project.title).all()

    # Build today's task list:
    # 1. Tasks explicitly pinned as today
    # 2. Tasks due today
    # Deduplicated
    q = Task.query.filter(Task.status != 'done')
    if project_id:
        q = q.filter(Task.project_id == project_id)

    all_active = q.all()

    seen = set()
    today_tasks = []

    # Pinned first
    for t in all_active:
        if t.is_today and t.id not in seen:
            seen.add(t.id)
            today_tasks.append(t)

    # Due today (not already added)
    for t in all_active:
        if t.due_date and t.due_date.date() == today and t.id not in seen:
            seen.add(t.id)
            today_tasks.append(t)

    # Sort: critical > high > medium > low, then by due_date
    priority_order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    today_tasks.sort(key=lambda t: (priority_order.get(t.priority, 2), t.due_date or datetime.max))

    # Overdue (not done, due before today)
    overdue_q = Task.query.filter(
        Task.due_date < datetime.utcnow(),
        Task.status != 'done'
    )
    if project_id:
        overdue_q = overdue_q.filter(Task.project_id == project_id)
    overdue_tasks = overdue_q.order_by(Task.due_date.asc()).all()

    # Stats
    total_today = len(today_tasks)
    done_today = Task.query.filter(
        db.func.date(Task.updated_at) == today,
        Task.status == 'done'
    ).count()

    # Running timer
    running_entry = TimeEntry.query.filter_by(ended_at=None).first()

    return render_template('focus.html',
        today_tasks=today_tasks,
        overdue_tasks=overdue_tasks,
        projects=projects,
        project_id=project_id,
        today=today,
        total_today=total_today,
        done_today=done_today,
        running_entry=running_entry,
    )


@focus_bp.route('/pin/<int:task_id>', methods=['POST'])
def pin_task(task_id):
    task = Task.query.get_or_404(task_id)
    task.is_today = not task.is_today
    db.session.commit()
    return jsonify({'success': True, 'is_today': task.is_today})


@focus_bp.route('/complete/<int:task_id>', methods=['POST'])
def complete_task(task_id):
    task = Task.query.get_or_404(task_id)
    task.status = 'done'
    task.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'success': True})
