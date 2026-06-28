from app import db
from datetime import datetime


class AppSettings(db.Model):
    __tablename__ = 'app_settings'

    id = db.Column(db.Integer, primary_key=True)

    # GitHub
    github_access_token = db.Column(db.String(256), nullable=True)
    github_username = db.Column(db.String(100), nullable=True)
    github_connected_at = db.Column(db.DateTime, nullable=True)
    github_auto_sync = db.Column(db.Boolean, default=False)
    github_sync_interval = db.Column(db.String(10), default='15')
    github_auto_import_issues = db.Column(db.Boolean, default=False)
    github_auto_close_tasks = db.Column(db.Boolean, default=False)
    github_token_valid = db.Column(db.Boolean, default=True)
    github_last_sync = db.Column(db.DateTime, nullable=True)
    github_last_error = db.Column(db.String(500), nullable=True)

    # General
    workspace_name = db.Column(db.String(100), default='DevPM')
    theme = db.Column(db.String(20), default='dark')
    default_layout = db.Column(db.String(20), default='list')
    compact_mode = db.Column(db.Boolean, default=False)
    accent_color = db.Column(db.String(20), default='#6c63ff')

    # Productivity
    default_task_priority = db.Column(db.String(20), default='medium')
    default_project_status = db.Column(db.String(30), default='planning')
    auto_archive_completed = db.Column(db.Boolean, default=False)
    show_completed_tasks = db.Column(db.Boolean, default=True)
    default_template = db.Column(db.String(100), default='')
    activity_logging = db.Column(db.Boolean, default=True)

    # Time Tracking
    work_hours_per_day = db.Column(db.Integer, default=8)
    week_starts_on = db.Column(db.String(10), default='monday')
    timer_reminder = db.Column(db.Boolean, default=False)
    idle_reminder = db.Column(db.Boolean, default=False)
    pomodoro_duration = db.Column(db.Integer, default=25)
    short_break_duration = db.Column(db.Integer, default=5)
    long_break_duration = db.Column(db.Integer, default=15)

    @classmethod
    def get(cls):
        settings = cls.query.first()
        if not settings:
            settings = cls()
            db.session.add(settings)
            db.session.commit()
        return settings


class Project(db.Model):
    __tablename__ = 'projects'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default='')
    status = db.Column(db.String(50), default='planning')
    priority = db.Column(db.String(20), default='medium')
    progress = db.Column(db.Integer, default=0)

    project_type = db.Column(db.String(50), default='web_app')
    tech_stack = db.Column(db.String(300), default='')
    github_link = db.Column(db.String(300), default='')
    deployment_link = db.Column(db.String(300), default='')
    tags = db.Column(db.String(300), default='')
    notes = db.Column(db.Text, default='')

    start_date = db.Column(db.DateTime, nullable=True)
    deadline = db.Column(db.DateTime, nullable=True)

    icon = db.Column(db.String(50), nullable=True)

    archived = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Phase 3: per-project GitHub sync timestamp
    github_synced_at = db.Column(db.DateTime, nullable=True)

    tasks = db.relationship('Task', backref='project', lazy=True, cascade='all, delete-orphan')
    activity_logs = db.relationship('ActivityLog', backref='project', lazy=True, cascade='all, delete-orphan')
    milestones = db.relationship('Milestone', backref='project', lazy=True, cascade='all, delete-orphan')

    @property
    def tag_list(self):
        if not self.tags:
            return []
        return [t.strip() for t in self.tags.split(',') if t.strip()]

    @property
    def tech_stack_list(self):
        if not self.tech_stack:
            return []
        return [t.strip() for t in self.tech_stack.split(',') if t.strip()]

    @property
    def task_count(self):
        return len(self.tasks)

    @property
    def completed_task_count(self):
        return sum(1 for t in self.tasks if t.status == 'done')

    @property
    def blocked_task_count(self):
        return sum(1 for t in self.tasks if t.status == 'blocked')

    @property
    def health_score(self):
        """0-100 health score based on progress, overdue tasks, blocked tasks."""
        score = 100
        overdue = sum(1 for t in self.tasks if t.is_overdue)
        blocked = self.blocked_task_count
        score -= overdue * 10
        score -= blocked * 5
        if self.is_overdue:
            score -= 20
        return max(0, min(100, score))

    @property
    def health_label(self):
        s = self.health_score
        if s >= 80:
            return 'healthy'
        if s >= 50:
            return 'at-risk'
        return 'critical'

    @property
    def status_color(self):
        colors = {
            'planning': 'status-planning',
            'building': 'status-building',
            'testing': 'status-testing',
            'deployed': 'status-deployed',
            'paused': 'status-paused',
            'completed': 'status-completed',
        }
        return colors.get(self.status, 'status-planning')

    @property
    def priority_color(self):
        colors = {
            'low': 'priority-low',
            'medium': 'priority-medium',
            'high': 'priority-high',
            'critical': 'priority-critical',
        }
        return colors.get(self.priority, 'priority-medium')

    @property
    def github_repo(self):
        import re
        if not self.github_link:
            return None
        match = re.search(r'github\.com/([^/\s?#]+/[^/\s?#]+)', self.github_link)
        if match:
            return match.group(1).rstrip('/')
        return None

    @property
    def is_overdue(self):
        if self.deadline and self.status not in ('completed', 'deployed'):
            return self.deadline < datetime.utcnow()
        return False

    @property
    def type_icon(self):
        if self.icon:
            return self.icon
        icons = {
            'website': 'globe',
            'web_app': 'zap',
            'mobile_app': 'smartphone',
            'desktop_software': 'monitor',
            'saas': 'cloud',
            'api': 'plug',
            'cybersecurity': 'shield',
            'ai_ml': 'bot',
            'other': 'package',
        }
        return icons.get(self.project_type, 'folder')

    @property
    def type_emoji(self):
        emojis = {
            'website': '🌐',
            'web_app': '⚡',
            'mobile_app': '📱',
            'desktop_software': '🖥️',
            'saas': '☁️',
            'api': '🔌',
            'cybersecurity': '🔒',
            'ai_ml': '🤖',
            'other': '📦',
        }
        return emojis.get(self.project_type, '📁')

    @property
    def active_milestone(self):
        return next((m for m in self.milestones if m.status == 'active'), None)

    @property
    def next_milestone(self):
        planned = sorted(
            [m for m in self.milestones if m.status in ('planned', 'active') and m.due_date],
            key=lambda m: m.due_date
        )
        return planned[0] if planned else None


class Milestone(db.Model):
    __tablename__ = 'milestones'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default='')
    due_date = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default='planned')  # planned, active, completed

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)

    tasks = db.relationship('Task', backref='milestone', lazy=True)

    @property
    def task_count(self):
        return len(self.tasks)

    @property
    def completed_task_count(self):
        return sum(1 for t in self.tasks if t.status == 'done')

    @property
    def progress(self):
        if not self.tasks:
            return 0
        return int(self.completed_task_count / len(self.tasks) * 100)

    @property
    def is_overdue(self):
        if self.due_date and self.status != 'completed':
            return self.due_date < datetime.utcnow()
        return False

    @property
    def status_color(self):
        colors = {
            'planned': 'status-planning',
            'active': 'status-building',
            'completed': 'status-completed',
        }
        return colors.get(self.status, 'status-planning')


class Task(db.Model):
    __tablename__ = 'tasks'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    milestone_id = db.Column(db.Integer, db.ForeignKey('milestones.id'), nullable=True)

    title = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text, default='')
    status = db.Column(db.String(20), default='todo')  # todo, in_progress, blocked, done
    priority = db.Column(db.String(20), default='medium')
    due_date = db.Column(db.DateTime, nullable=True)

    # Phase 2: Focus Mode pinning
    is_today = db.Column(db.Boolean, default=False)

    # Phase 2: explicit GitHub issue link
    github_issue_number = db.Column(db.Integer, nullable=True)
    github_issue_url = db.Column(db.String(300), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    time_entries = db.relationship('TimeEntry', backref='task', lazy=True, cascade='all, delete-orphan')

    @property
    def is_overdue(self):
        if self.due_date and self.status != 'done':
            return self.due_date < datetime.utcnow()
        return False

    @property
    def priority_color(self):
        colors = {
            'low': 'priority-low',
            'medium': 'priority-medium',
            'high': 'priority-high',
            'critical': 'priority-critical',
        }
        return colors.get(self.priority, 'priority-medium')

    @property
    def is_github_imported(self):
        return self.github_issue_number is not None or (
            self.title.startswith('[Issue #') or self.title.startswith('[PR #')
        )


class TimeEntry(db.Model):
    __tablename__ = 'time_entries'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=True)

    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ended_at = db.Column(db.DateTime, nullable=True)
    duration_seconds = db.Column(db.Integer, nullable=True)
    note = db.Column(db.String(300), default='')

    # Phase 2: Pomodoro tracking
    is_pomodoro = db.Column(db.Boolean, default=False)
    pomodoro_session = db.Column(db.Integer, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def is_running(self):
        return self.ended_at is None

    @property
    def duration(self):
        if self.duration_seconds is not None:
            return self.duration_seconds
        if self.ended_at:
            return int((self.ended_at - self.started_at).total_seconds())
        return int((datetime.utcnow() - self.started_at).total_seconds())

    @property
    def duration_display(self):
        secs = self.duration
        h = secs // 3600
        m = (secs % 3600) // 60
        if h:
            return f'{h}h {m}m'
        return f'{m}m'


class ProjectTemplate(db.Model):
    __tablename__ = 'project_templates'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default='')
    project_type = db.Column(db.String(50), default='web_app')
    tech_stack = db.Column(db.String(300), default='')
    tags = db.Column(db.String(300), default='')
    notes = db.Column(db.Text, default='')
    tasks_json = db.Column(db.Text, default='[]')
    is_builtin = db.Column(db.Boolean, default=False)
    source_project_id = db.Column(db.Integer, nullable=True)
    custom_icon = db.Column(db.String(20), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def task_list(self):
        import json
        try:
            return json.loads(self.tasks_json or '[]')
        except Exception:
            return []

    @property
    def tech_stack_list(self):
        if not self.tech_stack:
            return []
        return [t.strip() for t in self.tech_stack.split(',') if t.strip()]

    @property
    def tag_list(self):
        if not self.tags:
            return []
        return [t.strip() for t in self.tags.split(',') if t.strip()]

    @property
    def type_icon(self):
        icons = {
            'website': 'globe',
            'web_app': 'zap',
            'mobile_app': 'smartphone',
            'desktop_software': 'monitor',
            'saas': 'cloud',
            'api': 'plug',
            'cybersecurity': 'shield',
            'ai_ml': 'bot',
            'other': 'package',
        }
        return icons.get(self.project_type, 'folder')


class GitHubCache(db.Model):
    __tablename__ = 'github_cache'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=False)
    data_type = db.Column(db.String(50), nullable=False)
    data_json = db.Column(db.Text, nullable=False, default='{}')
    fetched_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('project_id', 'data_type'),)


class Prompt(db.Model):
    __tablename__ = 'prompts'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, default='')
    content = db.Column(db.Text, nullable=False)
    tags = db.Column(db.String(500), default='')
    is_favorite = db.Column(db.Boolean, default=False)
    is_builtin = db.Column(db.Boolean, default=False)

    # Phase 2: recency and usage tracking
    use_count = db.Column(db.Integer, default=0)
    last_used_at = db.Column(db.DateTime, nullable=True)

    # Phase 2: project type suggestions
    project_type_hint = db.Column(db.String(200), default='')

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def tag_list(self):
        if not self.tags:
            return []
        return [t.strip() for t in self.tags.split(',') if t.strip()]

    @property
    def category_color(self):
        colors = {
            'UI/UX': 'purple',
            'Backend': 'blue',
            'Security': 'red',
            'Project Audit': 'orange',
            'GitHub / DevOps': 'green',
            'AI / Prompt Engineering': 'cyan',
            'Productivity': 'yellow',
            'Documentation': 'pink',
        }
        return colors.get(self.category, 'purple')


class ActivityLog(db.Model):
    __tablename__ = 'activity_logs'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    detail = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def action_icon(self):
        icons = {
            'project_created': 'sparkles',
            'project_updated': 'pencil',
            'project_deleted': 'trash-2',
            'project_archived': 'archive',
            'task_created': 'plus-circle',
            'task_completed': 'check-circle',
            'task_updated': 'pencil',
            'task_deleted': 'trash-2',
            'note_added': 'file-text',
            'timer_started': 'play',
            'timer_stopped': 'stop-circle',
            'time_logged': 'clock',
            'time_deleted': 'trash-2',
            'milestone_created': 'flag',
            'milestone_completed': 'flag-triangle-right',
            'github_synced': 'git-branch',
        }
        return icons.get(self.action, 'activity')


class OperationalLog(db.Model):
    """Phase 3: Internal event log for scheduler, sync, and automation events."""
    __tablename__ = 'operational_logs'

    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), nullable=False)  # scheduler, github, backup, migration
    event_type = db.Column(db.String(100), nullable=False)  # sync_started, sync_failed, etc.
    message = db.Column(db.String(500), nullable=False)
    detail = db.Column(db.Text, default='')
    level = db.Column(db.String(10), default='info')  # info, warn, error
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SchemaVersion(db.Model):
    """Phase 3: Migration version tracker."""
    __tablename__ = 'schema_versions'

    id = db.Column(db.Integer, primary_key=True)
    version = db.Column(db.String(50), nullable=False, unique=True)
    applied_at = db.Column(db.DateTime, default=datetime.utcnow)
    description = db.Column(db.String(200), default='')
