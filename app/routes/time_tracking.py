from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from app import db
from app.models import TimeEntry, Task, Project, AppSettings
from app.utils.activity import log_activity
from datetime import datetime, timedelta
from sqlalchemy import func

time_bp = Blueprint('time', __name__, url_prefix='/time')


@time_bp.route('/')
def index():
    week_offset = request.args.get('week', 0, type=int)
    today = datetime.utcnow().date()

    s = AppSettings.query.first()
    week_starts_on = (s.week_starts_on if s else None) or 'monday'

    if week_starts_on == 'sunday':
        # today.weekday(): Mon=0 … Sun=6; for Sunday start: days_since_sunday = (weekday+1)%7
        days_since_start = (today.weekday() + 1) % 7
    else:
        days_since_start = today.weekday()  # Mon=0

    week_start = today - timedelta(days=days_since_start) + timedelta(weeks=week_offset)
    week_end = week_start + timedelta(days=6)

    entries = TimeEntry.query.filter(
        TimeEntry.ended_at.isnot(None),
        func.date(TimeEntry.started_at) >= week_start,
        func.date(TimeEntry.started_at) <= week_end,
    ).order_by(TimeEntry.started_at.desc()).all()

    running_entry = TimeEntry.query.filter_by(ended_at=None).first()

    projects = Project.query.filter_by(archived=False).order_by(Project.title).all()

    project_totals = {}
    day_totals = {week_start + timedelta(days=i): 0 for i in range(7)}
    total_seconds = 0

    for entry in entries:
        pid = entry.project_id
        secs = entry.duration
        project_totals[pid] = project_totals.get(pid, 0) + secs
        total_seconds += secs
        day = entry.started_at.date()
        if day in day_totals:
            day_totals[day] += secs

    project_map = {p.id: p for p in projects}
    max_day = max(day_totals.values()) if any(day_totals.values()) else 1
    max_project = max(project_totals.values()) if project_totals else 1

    sorted_project_totals = sorted(project_totals.items(), key=lambda x: x[1], reverse=True)

    prev_week = week_offset - 1
    next_week = week_offset + 1

    return render_template('time/index.html',
        entries=entries,
        running_entry=running_entry,
        projects=projects,
        project_map=project_map,
        project_totals=sorted_project_totals,
        day_totals=day_totals,
        total_seconds=total_seconds,
        max_day=max_day,
        max_project=max_project,
        week_start=week_start,
        week_end=week_end,
        week_offset=week_offset,
        prev_week=prev_week,
        next_week=next_week,
        today=today,
    )


@time_bp.route('/start/<int:task_id>', methods=['POST'])
def start(task_id):
    task = Task.query.get_or_404(task_id)

    existing = TimeEntry.query.filter_by(ended_at=None).first()
    if existing:
        existing.ended_at = datetime.utcnow()
        existing.duration_seconds = int((existing.ended_at - existing.started_at).total_seconds())
        db.session.add(existing)
        log_activity(existing.project_id, 'timer_stopped',
                     f'Timer stopped: {existing.task.title if existing.task else "Unknown task"}')

    entry = TimeEntry(
        project_id=task.project_id,
        task_id=task_id,
        started_at=datetime.utcnow(),
    )
    db.session.add(entry)
    log_activity(task.project_id, 'timer_started', f'Timer started: {task.title}')
    db.session.commit()

    return jsonify({
        'success': True,
        'entry_id': entry.id,
        'started_at': entry.started_at.isoformat(),
        'task_id': task_id,
    })


@time_bp.route('/stop/<int:task_id>', methods=['POST'])
def stop(task_id):
    entry = TimeEntry.query.filter_by(task_id=task_id, ended_at=None).first()

    if not entry:
        return jsonify({'success': False, 'error': 'No running timer for this task'}), 404

    entry.ended_at = datetime.utcnow()
    entry.duration_seconds = int((entry.ended_at - entry.started_at).total_seconds())
    log_activity(entry.project_id, 'timer_stopped',
                 f'Timer stopped: {entry.task.title if entry.task else "Unknown task"} ({entry.duration_display})')
    db.session.commit()

    return jsonify({
        'success': True,
        'duration_display': entry.duration_display,
        'duration_seconds': entry.duration_seconds,
    })


@time_bp.route('/log', methods=['POST'])
def log():
    project_id = request.form.get('project_id', type=int)
    task_id = request.form.get('task_id', type=int) or None
    hours = request.form.get('hours', 0, type=float)
    minutes = request.form.get('minutes', 0, type=float)
    note = request.form.get('note', '').strip()
    date_str = request.form.get('date', '')

    if not project_id:
        flash('Project is required.', 'error')
        return redirect(url_for('time.index'))

    project = Project.query.get(project_id)
    if not project:
        flash('Project not found.', 'error')
        return redirect(url_for('time.index'))

    total_seconds = int(hours * 3600 + minutes * 60)
    if total_seconds <= 0:
        flash('Please enter a duration greater than 0.', 'error')
        return redirect(url_for('time.index'))

    try:
        log_date = datetime.strptime(date_str, '%Y-%m-%d') if date_str else datetime.utcnow()
    except ValueError:
        log_date = datetime.utcnow()

    entry = TimeEntry(
        project_id=project_id,
        task_id=task_id,
        started_at=log_date,
        ended_at=log_date + timedelta(seconds=total_seconds),
        duration_seconds=total_seconds,
        note=note,
    )
    db.session.add(entry)

    h = int(hours)
    m = int(minutes)
    duration_str = f'{h}h {m}m' if h else f'{m}m'
    log_activity(project_id, 'time_logged',
                 f'Manually logged {duration_str} on {project.title}' + (f' — {note}' if note else ''))
    db.session.commit()

    flash('Time logged!', 'success')
    return redirect(url_for('time.index'))


@time_bp.route('/delete/<int:entry_id>', methods=['POST'])
def delete(entry_id):
    entry = TimeEntry.query.get_or_404(entry_id)
    project_id = entry.project_id
    duration_str = entry.duration_display
    task_title = entry.task.title if entry.task else 'Unknown task'

    log_activity(project_id, 'time_deleted',
                 f'Deleted time entry: {duration_str} on {task_title}')
    db.session.delete(entry)
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'success': True})
    flash('Entry deleted.', 'success')
    return redirect(url_for('time.index'))


@time_bp.route('/running', methods=['GET'])
def running():
    entry = TimeEntry.query.filter_by(ended_at=None).first()
    if entry:
        return jsonify({
            'running': True,
            'task_id': entry.task_id,
            'entry_id': entry.id,
            'started_at': entry.started_at.isoformat(),
            'elapsed_seconds': entry.duration,
        })
    return jsonify({'running': False})
