import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


def create_app():
    app = Flask(__name__, template_folder='../templates', static_folder='../static')

    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(
        os.path.dirname(os.path.dirname(__file__)), 'database', 'devpm.db'
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)

    @app.after_request
    def patch_cookies(response):
        set_cookies = [(k, v) for k, v in response.headers if k.lower() == 'set-cookie']
        for k, v in set_cookies:
            response.headers.remove(k)
        for k, v in set_cookies:
            if 'samesite' not in v.lower():
                v = v + '; SameSite=None; Secure'
            response.headers.add(k, v)
        return response

    @app.context_processor
    def inject_globals():
        from app.models import AppSettings, Project
        settings = AppSettings.query.first()
        sidebar_projects = Project.query.filter_by(archived=False).order_by(
            Project.updated_at.desc()
        ).limit(8).all()
        return {'settings': settings, 'sidebar_projects': sidebar_projects}

    from app.routes.main import main_bp
    from app.routes.projects import projects_bp
    from app.routes.tasks import tasks_bp
    from app.routes.api import api_bp
    from app.routes.time_tracking import time_bp
    from app.routes.templates import templates_bp
    from app.routes.github_oauth import github_bp
    from app.routes.settings import settings_bp
    from app.routes.prompts import prompts_bp
    from app.routes.milestones import milestones_bp
    from app.routes.focus import focus_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(projects_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(api_bp, url_prefix='/app')
    app.register_blueprint(time_bp)
    app.register_blueprint(templates_bp)
    app.register_blueprint(github_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(prompts_bp)
    app.register_blueprint(milestones_bp)
    app.register_blueprint(focus_bp)

    @app.template_filter('timeago')
    def timeago_filter(dt):
        if not dt:
            return 'Never'
        now = datetime.utcnow()
        diff = now - dt
        seconds = diff.total_seconds()
        if seconds < 60:
            return 'Just now'
        elif seconds < 3600:
            return f'{int(seconds // 60)}m ago'
        elif seconds < 86400:
            return f'{int(seconds // 3600)}h ago'
        elif seconds < 604800:
            return f'{int(seconds // 86400)}d ago'
        else:
            return dt.strftime('%b %d, %Y')

    @app.template_filter('datefmt')
    def datefmt_filter(dt):
        if not dt:
            return '—'
        return dt.strftime('%b %d, %Y')

    with app.app_context():
        db.create_all()
        _run_migrations()
        _seed_demo_data()
        _cleanup_orphaned_timers()

    from app.scheduler import start_scheduler
    start_scheduler(app)

    return app


def _run_migrations():
    """Phase 3: Run all pending schema migrations."""
    from app.migrations import run_migrations
    run_migrations(db)


def _cleanup_orphaned_timers():
    import logging
    from app.models import TimeEntry
    log = logging.getLogger('devpm.startup')
    try:
        orphans = TimeEntry.query.filter_by(ended_at=None).all()
        if not orphans:
            return
        now = datetime.utcnow()
        for entry in orphans:
            entry.ended_at = now
            entry.duration_seconds = max(0, int((now - entry.started_at).total_seconds()))
            log.warning(
                f'[Startup] Closed orphaned timer entry #{entry.id} '
                f'(task_id={entry.task_id}, started={entry.started_at.isoformat()})'
            )
        db.session.commit()
    except Exception as e:
        log.error(f'[Startup] Failed to clean orphaned timers: {e}')
        db.session.rollback()


def _seed_demo_data():
    from app.models import Project, Task, ActivityLog, AppSettings
    from datetime import datetime, timedelta

    if Project.query.first():
        return

    AppSettings()

    projects_data = [
        {
            'title': 'SaaS Dashboard Platform',
            'description': 'A multi-tenant analytics SaaS platform with real-time dashboards and team collaboration features.',
            'status': 'building',
            'priority': 'critical',
            'progress': 65,
            'project_type': 'saas',
            'tech_stack': 'React, Node.js, PostgreSQL, Redis',
            'github_link': 'https://github.com/alexdev/saas-dashboard',
            'deployment_link': 'https://dashboard.example.com',
            'tags': 'saas,react,nodejs,analytics',
            'start_date': datetime.utcnow() - timedelta(days=45),
            'deadline': datetime.utcnow() + timedelta(days=30),
        },
        {
            'title': 'AI Code Review Bot',
            'description': 'GitHub App that automatically reviews pull requests using GPT-4 and provides intelligent suggestions.',
            'status': 'testing',
            'priority': 'high',
            'progress': 85,
            'project_type': 'ai_ml',
            'tech_stack': 'Python, FastAPI, OpenAI API, GitHub API',
            'github_link': 'https://github.com/alexdev/ai-review-bot',
            'deployment_link': '',
            'tags': 'ai,python,github,automation',
            'start_date': datetime.utcnow() - timedelta(days=60),
            'deadline': datetime.utcnow() + timedelta(days=7),
        },
        {
            'title': 'Portfolio v3',
            'description': 'Complete redesign of personal portfolio with case studies, blog, and interactive 3D elements.',
            'status': 'planning',
            'priority': 'medium',
            'progress': 15,
            'project_type': 'website',
            'tech_stack': 'Next.js, Three.js, Tailwind, Framer Motion',
            'github_link': 'https://github.com/alexdev/portfolio-v3',
            'deployment_link': '',
            'tags': 'portfolio,nextjs,design',
            'start_date': datetime.utcnow() - timedelta(days=5),
            'deadline': datetime.utcnow() + timedelta(days=45),
        },
        {
            'title': 'DevPM App',
            'description': 'Personal project management tool built specifically for developers and indie hackers.',
            'status': 'deployed',
            'priority': 'high',
            'progress': 100,
            'project_type': 'web_app',
            'tech_stack': 'Flask, SQLite, HTML/CSS/JS',
            'github_link': 'https://github.com/alexdev/devpm',
            'deployment_link': 'https://devpm.example.com',
            'tags': 'flask,python,productivity',
            'start_date': datetime.utcnow() - timedelta(days=90),
            'deadline': datetime.utcnow() - timedelta(days=10),
        },
        {
            'title': 'CLI Tool — git-flow helper',
            'description': 'A smart CLI utility that automates common git-flow patterns with one-liners and AI commit messages.',
            'status': 'paused',
            'priority': 'low',
            'progress': 30,
            'project_type': 'other',
            'tech_stack': 'Python, Click, GitPython',
            'github_link': 'https://github.com/alexdev/git-helper',
            'deployment_link': '',
            'tags': 'cli,python,git,tools',
            'start_date': datetime.utcnow() - timedelta(days=30),
            'deadline': None,
        },
    ]

    projects = []
    for pd in projects_data:
        p = Project(**pd)
        db.session.add(p)
        projects.append(p)

    db.session.flush()

    tasks_data = [
        (projects[0].id, 'Set up CI/CD pipeline', 'Configure GitHub Actions for automated testing and deployment', 'done', 'high', datetime.utcnow() - timedelta(days=2)),
        (projects[0].id, 'Implement real-time charts', 'Use WebSockets + Chart.js for live data updates', 'in_progress', 'critical', datetime.utcnow() + timedelta(days=3)),
        (projects[0].id, 'Add team invite flow', 'Email invitations with role-based access', 'todo', 'high', datetime.utcnow() + timedelta(days=10)),
        (projects[0].id, 'Stripe billing integration', 'Implement subscription plans and payment flow', 'todo', 'critical', datetime.utcnow() + timedelta(days=15)),
        (projects[1].id, 'Fine-tune prompt engineering', 'Optimize system prompts for more precise code review suggestions', 'done', 'high', datetime.utcnow() - timedelta(days=5)),
        (projects[1].id, 'Write unit tests', 'Cover all edge cases in the PR analysis pipeline', 'in_progress', 'high', datetime.utcnow() + timedelta(days=2)),
        (projects[1].id, 'Publish to GitHub Marketplace', 'Go through GitHub app review process', 'todo', 'medium', datetime.utcnow() + timedelta(days=14)),
        (projects[2].id, 'Design system setup', 'Choose fonts, color palette, and component library', 'in_progress', 'medium', datetime.utcnow() + timedelta(days=5)),
        (projects[2].id, 'Write case studies', 'Document 5 key projects with process and outcomes', 'todo', 'low', datetime.utcnow() + timedelta(days=20)),
        (projects[4].id, 'Implement AI commit messages', 'Use OpenAI API to generate smart commit messages from diffs', 'todo', 'medium', None),
    ]

    for proj_id, title, desc, status, priority, due in tasks_data:
        t = Task(
            project_id=proj_id,
            title=title,
            description=desc,
            status=status,
            priority=priority,
            due_date=due
        )
        db.session.add(t)

    activity_data = [
        (projects[0].id, 'project_updated', 'Updated progress to 65%'),
        (projects[1].id, 'task_completed', 'Completed: Fine-tune prompt engineering'),
        (projects[0].id, 'task_created', 'Added task: Stripe billing integration'),
        (projects[2].id, 'project_created', 'Started Portfolio v3'),
        (projects[3].id, 'project_updated', 'Marked as Deployed'),
    ]

    for i, (proj_id, action, detail) in enumerate(activity_data):
        a = ActivityLog(
            project_id=proj_id,
            action=action,
            detail=detail,
            created_at=datetime.utcnow() - timedelta(hours=i * 3)
        )
        db.session.add(a)

    db.session.commit()
