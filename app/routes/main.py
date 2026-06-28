from flask import Blueprint, render_template, request
from app import db
from app.models import Project, Task, ActivityLog, Milestone
from datetime import datetime, timedelta

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def dashboard():
    projects = Project.query.filter_by(archived=False).order_by(Project.updated_at.desc()).all()

    total = len(projects)
    active = sum(1 for p in projects if p.status in ('building', 'testing', 'planning'))
    completed = sum(1 for p in projects if p.status in ('completed', 'deployed'))
    paused = sum(1 for p in projects if p.status == 'paused')

    today = datetime.utcnow().date()
    tasks_due_today = Task.query.filter(
        db.func.date(Task.due_date) == today,
        Task.status != 'done'
    ).all()

    recent_projects = sorted(projects, key=lambda p: p.updated_at or p.created_at, reverse=True)[:5]

    recent_activity = ActivityLog.query.order_by(
        ActivityLog.created_at.desc()
    ).limit(10).all()

    overdue_tasks = Task.query.filter(
        Task.due_date < datetime.utcnow(),
        Task.status != 'done'
    ).all()

    today_focus = Task.query.filter(
        db.or_(
            db.func.date(Task.due_date) == today,
            Task.is_today == True
        ),
        Task.status != 'done'
    ).order_by(Task.priority.desc()).limit(10).all()

    status_counts = {
        'planning': sum(1 for p in projects if p.status == 'planning'),
        'building': sum(1 for p in projects if p.status == 'building'),
        'testing': sum(1 for p in projects if p.status == 'testing'),
        'deployed': sum(1 for p in projects if p.status == 'deployed'),
        'paused': sum(1 for p in projects if p.status == 'paused'),
        'completed': sum(1 for p in projects if p.status == 'completed'),
    }

    # Phase 2: Dashboard Intelligence
    # Project health indicators
    at_risk = [p for p in projects if p.health_label in ('at-risk', 'critical')
               and p.status not in ('completed', 'deployed', 'paused')]

    # Blocked tasks visibility
    blocked_tasks = Task.query.filter_by(status='blocked').all()

    # Upcoming milestone highlights (next 14 days)
    soon = datetime.utcnow() + timedelta(days=14)
    upcoming_milestones = Milestone.query.filter(
        Milestone.status != 'completed',
        Milestone.due_date.isnot(None),
        Milestone.due_date <= soon,
        Milestone.due_date >= datetime.utcnow(),
    ).order_by(Milestone.due_date.asc()).limit(5).all()

    # Focus recommendations: high/critical tasks not yet in progress
    priority_order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    focus_recs = sorted(
        [t for t in Task.query.filter(
            Task.status == 'todo',
            Task.priority.in_(['critical', 'high'])
        ).all()],
        key=lambda t: priority_order.get(t.priority, 2)
    )[:5]

    return render_template('dashboard.html',
        projects=projects,
        total=total,
        active=active,
        completed=completed,
        paused=paused,
        tasks_due_today=tasks_due_today,
        recent_projects=recent_projects,
        recent_activity=recent_activity,
        overdue_tasks=overdue_tasks,
        today_focus=today_focus,
        status_counts=status_counts,
        at_risk=at_risk,
        blocked_tasks=blocked_tasks,
        upcoming_milestones=upcoming_milestones,
        focus_recs=focus_recs,
    )


@main_bp.route('/kanban')
def kanban():
    projects = Project.query.filter_by(archived=False).order_by(Project.title).all()
    project_id = request.args.get('project_id', type=int)

    active_project_ids = [p.id for p in projects]
    task_query = Task.query.filter(Task.project_id.in_(active_project_ids))
    if project_id:
        task_query = task_query.filter(Task.project_id == project_id)

    tasks = task_query.order_by(Task.priority.desc(), Task.created_at).all()

    todo = [t for t in tasks if t.status == 'todo']
    in_progress = [t for t in tasks if t.status == 'in_progress']
    blocked = [t for t in tasks if t.status == 'blocked']
    done = [t for t in tasks if t.status == 'done']

    project_map = {p.id: p for p in projects}

    return render_template('kanban.html',
        projects=projects,
        project_id=project_id,
        todo=todo,
        in_progress=in_progress,
        blocked=blocked,
        done=done,
        project_map=project_map,
    )


@main_bp.route('/search')
def search():
    query = request.args.get('q', '').strip()
    results = []

    if query:
        results = Project.query.filter_by(archived=False).filter(
            db.or_(
                Project.title.ilike(f'%{query}%'),
                Project.description.ilike(f'%{query}%'),
                Project.tech_stack.ilike(f'%{query}%'),
                Project.tags.ilike(f'%{query}%'),
            )
        ).all()

    return render_template('search.html', results=results, query=query)
