"""
Centralized activity logging utility.
Single source of truth — import this everywhere instead of duplicating _log_activity.
"""
from datetime import datetime


def log_activity(project_id, action, detail):
    """
    Write an ActivityLog entry if activity_logging is enabled in AppSettings.
    Safe to call from any route or background thread that has an active app context.
    Does NOT commit — callers are responsible for db.session.commit().
    """
    from app import db
    from app.models import ActivityLog, AppSettings

    try:
        s = AppSettings.query.first()
        if s and s.activity_logging is False:
            return
        log = ActivityLog(
            project_id=project_id,
            action=action,
            detail=detail,
            created_at=datetime.utcnow(),
        )
        db.session.add(log)
    except Exception:
        # Never let logging crash the caller
        pass
