import json
import io
import os
import zipfile
from flask import Blueprint, render_template, redirect, url_for, flash, request, send_file, abort, current_app
from app import db
from app.models import Project, Task, ProjectTemplate, ActivityLog
from datetime import datetime

templates_bp = Blueprint('templates', __name__, url_prefix='/templates')

BUILTIN_TEMPLATES = {
    'fullstack-saas': {
        'slug': 'fullstack-saas',
        'name': 'Full-Stack SaaS Starter',
        'description': 'Production-ready SaaS starter with auth, billing, dashboard, PostgreSQL, and deployment setup.',
        'icon': '🚀',
        'difficulty': 'Advanced',
        'difficulty_color': 'red',
        'project_type': 'saas',
        'tech_stack': 'Next.js, TypeScript, Tailwind, Prisma, PostgreSQL',
        'tags': 'saas,nextjs,typescript,prisma,stripe,startup',
        'tasks': [
            {'title': 'Setup authentication system', 'priority': 'critical'},
            {'title': 'Configure Prisma + PostgreSQL', 'priority': 'high'},
            {'title': 'Build landing page', 'priority': 'high'},
            {'title': 'Implement billing system', 'priority': 'critical'},
            {'title': 'Deploy to Vercel', 'priority': 'high'},
        ],
        'notes': '## Full-Stack SaaS Starter\n\nModern SaaS architecture optimized for rapid startup development.',
        'features': ['Auth', 'Billing', 'Dashboard', 'Prisma', 'Deployment Ready'],
        'has_zip': True,
    },
    'ai-saas': {
        'slug': 'ai-saas',
        'name': 'AI SaaS Starter',
        'description': 'Modern AI startup boilerplate with chat UI, streaming responses, token tracking, and multi-model support.',
        'icon': '🤖',
        'difficulty': 'Advanced',
        'difficulty_color': 'red',
        'project_type': 'ai_app',
        'tech_stack': 'Next.js, Vercel AI SDK, PostgreSQL, Tailwind',
        'tags': 'ai,llm,chatgpt,claude,rag,saas',
        'tasks': [
            {'title': 'Setup AI provider SDKs', 'priority': 'critical'},
            {'title': 'Build streaming chat UI', 'priority': 'high'},
            {'title': 'Implement conversation history', 'priority': 'high'},
            {'title': 'Setup vector database', 'priority': 'medium'},
            {'title': 'Deploy AI app', 'priority': 'high'},
        ],
        'notes': '## AI SaaS Starter\n\nProduction-ready AI application architecture.',
        'features': ['Streaming Chat', 'Multi-LLM', 'Token Tracking', 'RAG Ready'],
        'has_zip': True,
    },
    'portfolio-blog': {
        'slug': 'portfolio-blog',
        'name': 'Developer Portfolio + Blog',
        'description': 'Modern developer portfolio with MDX blog, animations, SEO, and project showcase.',
        'icon': '🎨',
        'difficulty': 'Intermediate',
        'difficulty_color': 'yellow',
        'project_type': 'portfolio',
        'tech_stack': 'Next.js, Tailwind, MDX, Framer Motion',
        'tags': 'portfolio,blog,developer,personal-brand',
        'tasks': [
            {'title': 'Setup hero section', 'priority': 'high'},
            {'title': 'Configure MDX blog', 'priority': 'high'},
            {'title': 'Add projects showcase', 'priority': 'medium'},
            {'title': 'Configure SEO', 'priority': 'medium'},
            {'title': 'Deploy portfolio', 'priority': 'high'},
        ],
        'notes': '## Developer Portfolio\n\nProfessional personal brand starter.',
        'features': ['Portfolio', 'Blog', 'SEO', 'Animations'],
        'has_zip': True,
    },
    'admin-dashboard': {
        'slug': 'admin-dashboard',
        'name': 'Internal Admin Dashboard',
        'description': 'Modern admin dashboard starter with analytics, CRUD tables, charts, and role-based access.',
        'icon': '📊',
        'difficulty': 'Advanced',
        'difficulty_color': 'red',
        'project_type': 'dashboard',
        'tech_stack': 'Next.js, Prisma, PostgreSQL, Recharts',
        'tags': 'dashboard,admin,crm,analytics',
        'tasks': [
            {'title': 'Build dashboard layout', 'priority': 'high'},
            {'title': 'Setup analytics widgets', 'priority': 'medium'},
            {'title': 'Implement RBAC', 'priority': 'critical'},
            {'title': 'Create CRUD tables', 'priority': 'high'},
            {'title': 'Deploy dashboard', 'priority': 'high'},
        ],
        'notes': '## Internal Dashboard\n\nScalable operations dashboard starter.',
        'features': ['Analytics', 'CRUD', 'RBAC', 'Charts'],
        'has_zip': True,
    },
    'rest-api': {
        'slug': 'rest-api',
        'name': 'REST API Starter',
        'description': 'Production-ready REST API architecture with auth, validation, logging, Docker, and Swagger.',
        'icon': '🛠️',
        'difficulty': 'Advanced',
        'difficulty_color': 'red',
        'project_type': 'backend',
        'tech_stack': 'Node.js, TypeScript, Express, Prisma, PostgreSQL',
        'tags': 'api,backend,nodejs,express,swagger',
        'tasks': [
            {'title': 'Setup Express server', 'priority': 'high'},
            {'title': 'Configure Prisma schema', 'priority': 'high'},
            {'title': 'Implement JWT auth', 'priority': 'critical'},
            {'title': 'Setup Swagger docs', 'priority': 'medium'},
            {'title': 'Dockerize application', 'priority': 'high'},
        ],
        'notes': '## REST API Starter\n\nProfessional scalable backend architecture.',
        'features': ['JWT Auth', 'Swagger', 'Docker', 'RBAC'],
        'has_zip': True,
    },
}


def _builtin_as_template_obj(slug):
    data = BUILTIN_TEMPLATES.get(slug)
    if not data:
        return None
    t = ProjectTemplate(
        name=data['name'],
        description=data['description'],
        project_type=data['project_type'],
        tech_stack=data['tech_stack'],
        tags=data['tags'],
        notes=data['notes'],
        tasks_json=json.dumps(data['tasks']),
        is_builtin=True,
    )
    t.slug = slug
    t.icon = data['icon']
    t.difficulty = data['difficulty']
    t.difficulty_color = data['difficulty_color']
    t.features = data.get('features', [])
    t.has_zip = data.get('has_zip', False)
    return t


@templates_bp.route('/')
def gallery():
    builtin = [_builtin_as_template_obj(slug) for slug in BUILTIN_TEMPLATES]
    user_templates = ProjectTemplate.query.filter_by(is_builtin=False).order_by(ProjectTemplate.created_at.desc()).all()
    for ut in user_templates:
        ut.slug = f'user-{ut.id}'
        ut.icon = ut.custom_icon if ut.custom_icon else ut.type_icon
        ut.is_emoji_icon = bool(ut.custom_icon)
        ut.difficulty = 'Custom'
        ut.difficulty_color = 'purple'
        ut.features = []
        ut.has_zip = False
    return render_template('templates/gallery.html', builtin_templates=builtin, user_templates=user_templates)


@templates_bp.route('/<slug>')
def detail(slug):
    if slug.startswith('user-'):
        tid = int(slug[5:])
        tmpl = ProjectTemplate.query.get_or_404(tid)
        tmpl.slug = slug
        tmpl.icon = tmpl.custom_icon if tmpl.custom_icon else tmpl.type_icon
        tmpl.is_emoji_icon = bool(tmpl.custom_icon)
        tmpl.difficulty = 'Custom'
        tmpl.difficulty_color = 'purple'
        tmpl.features = []
        tmpl.has_zip = False
    else:
        tmpl = _builtin_as_template_obj(slug)
        if not tmpl:
            abort(404)
    return render_template('templates/detail.html', tmpl=tmpl, is_user_tmpl=slug.startswith('user-'))


@templates_bp.route('/<slug>/use-default')
def use_template_default(slug):
    """Create a project directly from the default template (no title prompt)."""
    if slug.startswith('user-'):
        tid = int(slug[5:])
        tmpl_db = ProjectTemplate.query.get_or_404(tid)
        name = tmpl_db.name
        description = tmpl_db.description
        project_type = tmpl_db.project_type
        tech_stack = tmpl_db.tech_stack
        tags = tmpl_db.tags
        notes = tmpl_db.notes
        tasks = tmpl_db.task_list
    else:
        data = BUILTIN_TEMPLATES.get(slug)
        if not data:
            abort(404)
        name = data['name']
        description = data['description']
        project_type = data['project_type']
        tech_stack = data['tech_stack']
        tags = data['tags']
        notes = data['notes']
        tasks = data['tasks']

    project_title = f'New {name} Project'
    project = Project(
        title=project_title,
        description=description,
        status='planning',
        priority='medium',
        progress=0,
        project_type=project_type,
        tech_stack=tech_stack,
        tags=tags,
        notes=notes,
    )
    db.session.add(project)
    db.session.flush()

    for t in tasks:
        task = Task(
            project_id=project.id,
            title=t['title'],
            priority=t.get('priority', 'medium'),
            status='todo',
        )
        db.session.add(task)

    log = ActivityLog(
        project_id=project.id,
        action='project_created',
        detail=f'Created from default template: {name}',
    )
    db.session.add(log)
    db.session.commit()

    flash(f'Project created from "{name}" template with {len(tasks)} tasks!', 'success')
    return redirect(url_for('projects.detail', project_id=project.id))


@templates_bp.route('/<slug>/use', methods=['POST'])
def use_template(slug):
    if slug.startswith('user-'):
        tid = int(slug[5:])
        tmpl_db = ProjectTemplate.query.get_or_404(tid)
        name = tmpl_db.name
        description = tmpl_db.description
        project_type = tmpl_db.project_type
        tech_stack = tmpl_db.tech_stack
        tags = tmpl_db.tags
        notes = tmpl_db.notes
        tasks = tmpl_db.task_list
    else:
        data = BUILTIN_TEMPLATES.get(slug)
        if not data:
            abort(404)
        name = data['name']
        description = data['description']
        project_type = data['project_type']
        tech_stack = data['tech_stack']
        tags = data['tags']
        notes = data['notes']
        tasks = data['tasks']

    project_title = request.form.get('title', '').strip() or f'New {name} Project'

    project = Project(
        title=project_title,
        description=description,
        status='planning',
        priority='medium',
        progress=0,
        project_type=project_type,
        tech_stack=tech_stack,
        tags=tags,
        notes=notes,
    )
    db.session.add(project)
    db.session.flush()

    for t in tasks:
        task = Task(
            project_id=project.id,
            title=t['title'],
            priority=t.get('priority', 'medium'),
            status='todo',
        )
        db.session.add(task)

    log = ActivityLog(
        project_id=project.id,
        action='project_created',
        detail=f'Created from template: {name}',
    )
    db.session.add(log)
    db.session.commit()

    flash(f'Project created from "{name}" template with {len(tasks)} tasks!', 'success')
    return redirect(url_for('projects.detail', project_id=project.id))


@templates_bp.route('/project/<int:project_id>/save', methods=['POST'])
def save_as_template(project_id):
    project = Project.query.get_or_404(project_id)
    template_name = request.form.get('template_name', '').strip() or f'{project.title} Template'

    tasks = [{'title': t.title, 'priority': t.priority} for t in project.tasks]

    custom_icon = request.form.get('custom_icon', '').strip()

    tmpl = ProjectTemplate(
        name=template_name,
        description=project.description,
        project_type=project.project_type,
        tech_stack=project.tech_stack,
        tags=project.tags,
        notes=project.notes,
        tasks_json=json.dumps(tasks),
        is_builtin=False,
        source_project_id=project.id,
        custom_icon=custom_icon if custom_icon else None,
    )
    db.session.add(tmpl)
    db.session.commit()

    flash(f'Saved "{template_name}" as a reusable template!', 'success')
    return redirect(url_for('templates.gallery'))


@templates_bp.route('/user/<int:template_id>/delete', methods=['POST'])
def delete_template(template_id):
    tmpl = ProjectTemplate.query.get_or_404(template_id)
    name = tmpl.name
    db.session.delete(tmpl)
    db.session.commit()
    flash(f'Template "{name}" deleted.', 'success')
    return redirect(url_for('templates.gallery'))


@templates_bp.route('/<slug>/download')
def download_zip(slug):
    data = BUILTIN_TEMPLATES.get(slug)
    if not data or not data.get('has_zip'):
        abort(404)

    filename = f"{slug}-starter.zip"
    zip_path = os.path.join(current_app.root_path, '..', 'static', 'zips', filename)
    zip_path = os.path.abspath(zip_path)

    if not os.path.isfile(zip_path):
        abort(404)

    return send_file(zip_path, as_attachment=True, download_name=filename, mimetype='application/zip')
