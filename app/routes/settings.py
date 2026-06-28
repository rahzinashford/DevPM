import json
import csv
import io
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, Response
from app import db
from app.models import AppSettings, Project, Task, TimeEntry, ActivityLog, ProjectTemplate, GitHubCache

settings_bp = Blueprint('settings', __name__)


@settings_bp.route('/settings')
def index():
    s = AppSettings.get()
    return render_template('settings.html', s=s, active_section=request.args.get('section', 'general'))


@settings_bp.route('/settings/save', methods=['POST'])
def save():
    s = AppSettings.get()
    section = request.form.get('section', 'general')

    if section == 'general':
        s.workspace_name = request.form.get('workspace_name', 'DevPM').strip() or 'DevPM'
        s.theme = request.form.get('theme', 'dark')
        s.default_layout = request.form.get('default_layout', 'list')
        s.compact_mode = 'compact_mode' in request.form
        s.accent_color = request.form.get('accent_color', '#6c63ff')

    elif section == 'github':
        s.github_auto_sync = 'github_auto_sync' in request.form
        s.github_sync_interval = request.form.get('github_sync_interval', '15')
        s.github_auto_import_issues = 'github_auto_import_issues' in request.form
        s.github_auto_close_tasks = 'github_auto_close_tasks' in request.form

    elif section == 'productivity':
        s.default_task_priority = request.form.get('default_task_priority', 'medium')
        s.default_project_status = request.form.get('default_project_status', 'planning')
        s.auto_archive_completed = 'auto_archive_completed' in request.form
        s.show_completed_tasks = 'show_completed_tasks' in request.form
        s.activity_logging = 'activity_logging' in request.form

    elif section == 'time':
        try:
            s.work_hours_per_day = max(1, min(24, int(request.form.get('work_hours_per_day', 8))))
        except (ValueError, TypeError):
            s.work_hours_per_day = 8
        s.week_starts_on = request.form.get('week_starts_on', 'monday')
        s.timer_reminder = 'timer_reminder' in request.form
        s.idle_reminder = 'idle_reminder' in request.form
        try:
            s.pomodoro_duration = max(1, min(120, int(request.form.get('pomodoro_duration', 25))))
        except (ValueError, TypeError):
            s.pomodoro_duration = 25
        try:
            s.short_break_duration = max(1, min(60, int(request.form.get('short_break_duration', 5))))
        except (ValueError, TypeError):
            s.short_break_duration = 5
        try:
            s.long_break_duration = max(1, min(120, int(request.form.get('long_break_duration', 15))))
        except (ValueError, TypeError):
            s.long_break_duration = 15

    db.session.commit()
    flash('Settings saved.', 'success')
    return redirect(url_for('settings.index', section=section))


# ── Data & Backup ────────────────────────────────────────────

@settings_bp.route('/settings/export/json')
def export_json():
    projects = Project.query.all()
    data = {
        'exported_at': datetime.utcnow().isoformat(),
        'version': '1.0',
        'projects': []
    }
    for p in projects:
        proj_data = {
            'id': p.id,
            'title': p.title,
            'description': p.description,
            'status': p.status,
            'priority': p.priority,
            'progress': p.progress,
            'project_type': p.project_type,
            'tech_stack': p.tech_stack,
            'github_link': p.github_link,
            'deployment_link': p.deployment_link,
            'tags': p.tags,
            'notes': p.notes,
            'archived': p.archived,
            'start_date': p.start_date.isoformat() if p.start_date else None,
            'deadline': p.deadline.isoformat() if p.deadline else None,
            'created_at': p.created_at.isoformat() if p.created_at else None,
            'tasks': []
        }
        for t in p.tasks:
            proj_data['tasks'].append({
                'id': t.id,
                'title': t.title,
                'description': t.description,
                'status': t.status,
                'priority': t.priority,
                'due_date': t.due_date.isoformat() if t.due_date else None,
                'created_at': t.created_at.isoformat() if t.created_at else None,
            })
        data['projects'].append(proj_data)

    out = json.dumps(data, indent=2)
    return Response(
        out,
        mimetype='application/json',
        headers={'Content-Disposition': f'attachment; filename=devpm-workspace-{datetime.utcnow().strftime("%Y%m%d")}.json'}
    )


@settings_bp.route('/settings/export/csv')
def export_csv():
    entries = (
        db.session.query(TimeEntry, Task, Project)
        .join(Project, TimeEntry.project_id == Project.id)
        .outerjoin(Task, TimeEntry.task_id == Task.id)
        .order_by(TimeEntry.started_at.desc())
        .all()
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Project', 'Task', 'Duration (minutes)', 'Note', 'Started At', 'Ended At'])

    for entry, task, project in entries:
        writer.writerow([
            entry.started_at.strftime('%Y-%m-%d') if entry.started_at else '',
            project.title if project else '',
            task.title if task else '',
            round(entry.duration / 60, 1),
            entry.note or '',
            entry.started_at.isoformat() if entry.started_at else '',
            entry.ended_at.isoformat() if entry.ended_at else 'Running',
        ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=devpm-timelogs-{datetime.utcnow().strftime("%Y%m%d")}.csv'}
    )


@settings_bp.route('/settings/export/backup')
def export_backup():
    s = AppSettings.get()
    projects = Project.query.all()
    templates = ProjectTemplate.query.all()
    activity = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(500).all()

    backup = {
        'exported_at': datetime.utcnow().isoformat(),
        'version': '1.0',
        'settings': {
            'workspace_name': s.workspace_name,
            'theme': s.theme,
            'default_layout': s.default_layout,
            'compact_mode': s.compact_mode,
            'accent_color': s.accent_color,
            'default_task_priority': s.default_task_priority,
            'default_project_status': s.default_project_status,
            'work_hours_per_day': s.work_hours_per_day,
            'week_starts_on': s.week_starts_on,
            'pomodoro_duration': s.pomodoro_duration,
            'short_break_duration': s.short_break_duration,
            'long_break_duration': s.long_break_duration,
        },
        'projects': [],
        'templates': [],
        'activity_log': [],
    }

    for p in projects:
        proj_data = {
            'title': p.title, 'description': p.description, 'status': p.status,
            'priority': p.priority, 'progress': p.progress, 'project_type': p.project_type,
            'tech_stack': p.tech_stack, 'github_link': p.github_link,
            'deployment_link': p.deployment_link, 'tags': p.tags, 'notes': p.notes,
            'archived': p.archived,
            'start_date': p.start_date.isoformat() if p.start_date else None,
            'deadline': p.deadline.isoformat() if p.deadline else None,
            'created_at': p.created_at.isoformat() if p.created_at else None,
            'tasks': [],
            'time_entries': [],
        }
        for t in p.tasks:
            proj_data['tasks'].append({
                'title': t.title, 'description': t.description,
                'status': t.status, 'priority': t.priority,
                'due_date': t.due_date.isoformat() if t.due_date else None,
            })
        for e in TimeEntry.query.filter_by(project_id=p.id).all():
            proj_data['time_entries'].append({
                'started_at': e.started_at.isoformat() if e.started_at else None,
                'ended_at': e.ended_at.isoformat() if e.ended_at else None,
                'duration_seconds': e.duration_seconds,
                'note': e.note,
            })
        backup['projects'].append(proj_data)

    for tmpl in templates:
        backup['templates'].append({
            'name': tmpl.name, 'description': tmpl.description,
            'project_type': tmpl.project_type, 'tech_stack': tmpl.tech_stack,
            'tags': tmpl.tags, 'tasks_json': tmpl.tasks_json,
            'is_builtin': tmpl.is_builtin,
        })

    for a in activity:
        backup['activity_log'].append({
            'action': a.action, 'detail': a.detail,
            'created_at': a.created_at.isoformat() if a.created_at else None,
        })

    out = json.dumps(backup, indent=2)
    return Response(
        out,
        mimetype='application/json',
        headers={'Content-Disposition': f'attachment; filename=devpm-backup-{datetime.utcnow().strftime("%Y%m%d-%H%M%S")}.json'}
    )


@settings_bp.route('/settings/clear-activity', methods=['POST'])
def clear_activity():
    ActivityLog.query.delete()
    db.session.commit()
    flash('Activity log cleared.', 'success')
    return redirect(url_for('settings.index', section='data'))


@settings_bp.route('/settings/reset-workspace', methods=['POST'])
def reset_workspace():
    confirm = request.form.get('confirm_reset', '')
    if confirm != 'RESET':
        flash('Reset cancelled — confirmation text did not match.', 'error')
        return redirect(url_for('settings.index', section='data'))

    try:
        ActivityLog.query.delete()
        TimeEntry.query.delete()
        GitHubCache.query.delete()
        Task.query.delete()
        ProjectTemplate.query.filter_by(is_builtin=False).delete()
        Project.query.delete()
        db.session.commit()
        flash('Workspace reset. All projects, tasks, time entries, and activity logs have been removed.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Reset failed: {str(e)}', 'error')

    return redirect(url_for('settings.index', section='data'))
