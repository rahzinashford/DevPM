from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from app import db
from app.models import Milestone, Project, Task, ActivityLog
from app.utils.activity import log_activity
from datetime import datetime

milestones_bp = Blueprint('milestones', __name__, url_prefix='/milestones')


@milestones_bp.route('/project/<int:project_id>/create', methods=['POST'])
def create(project_id):
    project = Project.query.get_or_404(project_id)
    title = request.form.get('title', '').strip()
    if not title:
        flash('Milestone title is required.', 'error')
        return redirect(url_for('projects.detail', project_id=project_id))

    due_date = None
    try:
        if request.form.get('due_date'):
            due_date = datetime.strptime(request.form.get('due_date'), '%Y-%m-%d')
    except ValueError:
        pass

    milestone = Milestone(
        project_id=project_id,
        title=title,
        description=request.form.get('description', ''),
        due_date=due_date,
        status=request.form.get('status', 'planned'),
    )
    db.session.add(milestone)
    log_activity(project_id, 'milestone_created', f'Created milestone: {title}')
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({
            'success': True,
            'milestone': {
                'id': milestone.id,
                'title': milestone.title,
                'status': milestone.status,
                'due_date': milestone.due_date.strftime('%Y-%m-%d') if milestone.due_date else '',
                'progress': milestone.progress,
            }
        })

    flash(f'Milestone "{title}" created!', 'success')
    return redirect(url_for('projects.detail', project_id=project_id))


@milestones_bp.route('/<int:milestone_id>/edit', methods=['POST'])
def edit(milestone_id):
    milestone = Milestone.query.get_or_404(milestone_id)
    title = request.form.get('title', milestone.title).strip()

    milestone.title = title
    milestone.description = request.form.get('description', milestone.description)
    milestone.status = request.form.get('status', milestone.status)

    if milestone.status == 'completed' and not milestone.completed_at:
        milestone.completed_at = datetime.utcnow()
    elif milestone.status != 'completed':
        milestone.completed_at = None

    try:
        if request.form.get('due_date'):
            milestone.due_date = datetime.strptime(request.form.get('due_date'), '%Y-%m-%d')
        else:
            milestone.due_date = None
    except ValueError:
        pass

    log_activity(milestone.project_id, 'milestone_completed' if milestone.status == 'completed' else 'project_updated',
                 f'Updated milestone: {title}')
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'success': True})

    flash('Milestone updated!', 'success')
    return redirect(url_for('projects.detail', project_id=milestone.project_id))


@milestones_bp.route('/<int:milestone_id>/delete', methods=['POST'])
def delete(milestone_id):
    milestone = Milestone.query.get_or_404(milestone_id)
    project_id = milestone.project_id

    # Unlink tasks from milestone
    for task in milestone.tasks:
        task.milestone_id = None

    title = milestone.title
    db.session.delete(milestone)
    db.session.commit()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'success': True})

    flash(f'Milestone "{title}" deleted.', 'success')
    return redirect(url_for('projects.detail', project_id=project_id))


@milestones_bp.route('/<int:milestone_id>/assign-task', methods=['POST'])
def assign_task(milestone_id):
    milestone = Milestone.query.get_or_404(milestone_id)
    task_id = request.json.get('task_id') if request.is_json else request.form.get('task_id', type=int)
    task = Task.query.get_or_404(task_id)

    if task.project_id != milestone.project_id:
        return jsonify({'error': 'Task belongs to a different project'}), 400

    task.milestone_id = milestone_id
    db.session.commit()
    return jsonify({'success': True})


@milestones_bp.route('/<int:milestone_id>/unassign-task', methods=['POST'])
def unassign_task(milestone_id):
    task_id = request.json.get('task_id') if request.is_json else request.form.get('task_id', type=int)
    task = Task.query.get_or_404(task_id)
    task.milestone_id = None
    db.session.commit()
    return jsonify({'success': True})
