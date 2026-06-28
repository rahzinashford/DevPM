from flask import Blueprint, render_template, redirect, url_for, flash, request
from app import db
from app.models import Project, Task, ActivityLog, AppSettings
from app.utils.activity import log_activity
from datetime import datetime

projects_bp = Blueprint('projects', __name__, url_prefix='/projects')

STATUSES = ['planning', 'building', 'testing', 'deployed', 'paused', 'completed']
PRIORITIES = ['low', 'medium', 'high', 'critical']
PROJECT_TYPES = ['website', 'web_app', 'mobile_app', 'desktop_software', 'saas', 'api', 'cybersecurity', 'ai_ml', 'other']


@projects_bp.route('/')
def index():
    status_filter = request.args.get('status', '')
    priority_filter = request.args.get('priority', '')
    type_filter = request.args.get('type', '')
    sort = request.args.get('sort', 'updated')
    show_archived = request.args.get('archived', '0') == '1'

    q = Project.query.filter_by(archived=show_archived)

    if status_filter:
        q = q.filter_by(status=status_filter)
    if priority_filter:
        q = q.filter_by(priority=priority_filter)
    if type_filter:
        q = q.filter_by(project_type=type_filter)

    sort_map = {
        'updated': Project.updated_at.desc(),
        'created': Project.created_at.desc(),
        'deadline': Project.deadline.asc(),
        'priority': Project.priority.desc(),
        'name': Project.title.asc(),
    }
    q = q.order_by(sort_map.get(sort, Project.updated_at.desc()))
    projects = q.all()

    return render_template('projects/index.html',
        projects=projects,
        statuses=STATUSES,
        priorities=PRIORITIES,
        project_types=PROJECT_TYPES,
        status_filter=status_filter,
        priority_filter=priority_filter,
        type_filter=type_filter,
        sort=sort,
        show_archived=show_archived,
    )


@projects_bp.route('/new', methods=['GET', 'POST'])
def create():
    s = AppSettings.get()

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        if not title:
            flash('Project title is required.', 'error')
            return render_template('projects/create.html',
                statuses=STATUSES, priorities=PRIORITIES, project_types=PROJECT_TYPES,
                form=request.form, default_status=s.default_project_status or 'planning',
                default_priority='medium')

        start_date = None
        deadline = None
        try:
            if request.form.get('start_date'):
                start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d')
            if request.form.get('deadline'):
                deadline = datetime.strptime(request.form.get('deadline'), '%Y-%m-%d')
        except ValueError:
            pass

        new_status = request.form.get('status', s.default_project_status or 'planning')

        project = Project(
            title=title,
            description=request.form.get('description', ''),
            status=new_status,
            priority=request.form.get('priority', 'medium'),
            progress=int(request.form.get('progress', 0) or 0),
            project_type=request.form.get('project_type', 'web_app'),
            icon=request.form.get('icon', '') or None,
            tech_stack=request.form.get('tech_stack', ''),
            github_link=request.form.get('github_link', ''),
            deployment_link=request.form.get('deployment_link', ''),
            tags=request.form.get('tags', ''),
            notes=request.form.get('notes', ''),
            start_date=start_date,
            deadline=deadline,
        )
        db.session.add(project)
        db.session.flush()

        log_activity(project.id, 'project_created', f'Created project: {title}')
        db.session.commit()

        flash(f'Project "{title}" created!', 'success')
        return redirect(url_for('projects.detail', project_id=project.id))

    return render_template('projects/create.html',
        statuses=STATUSES, priorities=PRIORITIES, project_types=PROJECT_TYPES,
        form={}, default_status=s.default_project_status or 'planning',
        default_priority='medium')


@projects_bp.route('/<int:project_id>')
def detail(project_id):
    project = Project.query.get_or_404(project_id)
    s = AppSettings.get()

    tasks = Task.query.filter_by(project_id=project_id).order_by(Task.created_at.desc()).all()
    activity = ActivityLog.query.filter_by(project_id=project_id).order_by(ActivityLog.created_at.desc()).limit(20).all()

    todo_tasks = [t for t in tasks if t.status == 'todo']
    in_progress_tasks = [t for t in tasks if t.status == 'in_progress']
    blocked_tasks = [t for t in tasks if t.status == 'blocked']
    done_tasks = [t for t in tasks if t.status == 'done']

    show_completed = s.show_completed_tasks if s.show_completed_tasks is not None else True

    return render_template('projects/detail.html',
        project=project,
        tasks=tasks,
        todo_tasks=todo_tasks,
        in_progress_tasks=in_progress_tasks,
        blocked_tasks=blocked_tasks,
        done_tasks=done_tasks,
        show_completed=show_completed,
        activity=activity,
        statuses=STATUSES,
        priorities=PRIORITIES,
        default_task_priority=s.default_task_priority or 'medium',
    )


@projects_bp.route('/<int:project_id>/edit', methods=['GET', 'POST'])
def edit(project_id):
    project = Project.query.get_or_404(project_id)
    s = AppSettings.get()

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        if not title:
            flash('Project title is required.', 'error')
        else:
            new_status = request.form.get('status', project.status)
            project.title = title
            project.description = request.form.get('description', '')
            project.status = new_status
            project.priority = request.form.get('priority', project.priority)
            project.progress = int(request.form.get('progress', project.progress) or 0)
            project.project_type = request.form.get('project_type', project.project_type)
            project.icon = request.form.get('icon', '') or None
            project.tech_stack = request.form.get('tech_stack', '')
            project.github_link = request.form.get('github_link', '')
            project.deployment_link = request.form.get('deployment_link', '')
            project.tags = request.form.get('tags', '')
            project.notes = request.form.get('notes', '')
            project.updated_at = datetime.utcnow()

            try:
                if request.form.get('start_date'):
                    project.start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d')
                if request.form.get('deadline'):
                    project.deadline = datetime.strptime(request.form.get('deadline'), '%Y-%m-%d')
                else:
                    project.deadline = None
            except ValueError:
                pass

            # Auto-archive when completed
            if new_status == 'completed' and s.auto_archive_completed and not project.archived:
                project.archived = True
                log_activity(project.id, 'project_archived', f'Auto-archived on completion: {title}')

            log_activity(project.id, 'project_updated', f'Updated project: {title}')
            db.session.commit()
            flash('Project updated!', 'success')

            if project.archived:
                return redirect(url_for('projects.index'))
            return redirect(url_for('projects.detail', project_id=project.id))

    return render_template('projects/edit.html',
        project=project,
        statuses=STATUSES,
        priorities=PRIORITIES,
        project_types=PROJECT_TYPES,
    )


@projects_bp.route('/<int:project_id>/delete', methods=['POST'])
def delete(project_id):
    project = Project.query.get_or_404(project_id)
    title = project.title
    db.session.delete(project)
    db.session.commit()
    flash(f'Project "{title}" deleted.', 'success')
    return redirect(url_for('projects.index'))


@projects_bp.route('/<int:project_id>/archive', methods=['POST'])
def archive(project_id):
    project = Project.query.get_or_404(project_id)
    project.archived = not project.archived
    action = 'Archived' if project.archived else 'Unarchived'
    log_activity(project.id, 'project_archived', f'{action} project: {project.title}')
    db.session.commit()
    flash(f'Project {action.lower()}.', 'success')
    return redirect(url_for('projects.index'))


