"""Storage facade: Supabase when SUPABASE_URL + SUPABASE_KEY are set, otherwise local SQLite."""
import config


def backend() -> str:
    return "supabase" if config.SUPABASE_URL and config.SUPABASE_KEY else "sqlite"


def _impl():
    if backend() == "supabase":
        from database import supabase_repository as impl
    else:
        from database import report_repository as impl
    return impl


def save_report(report):
    return _impl().save_report(report)


def get_report(scan_id):
    return _impl().get_report(scan_id)


def get_previous_report(target_url, before_created_at):
    return _impl().get_previous_report(target_url, before_created_at)


def list_recent(limit=20):
    return _impl().list_recent(limit)
