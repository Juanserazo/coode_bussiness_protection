"""Offline commands for copying the old data and linking trusted identities."""
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import func, select, update

from .database import SessionLocal
from .models import Account, Alert, Asset, Company, Observation, Report


def read_datetime(value):
    if value is None:
        return None
    result = datetime.fromisoformat(value)
    return result if result.tzinfo is not None else result.replace(tzinfo=UTC)


def import_django(path):
    source = Path(path).resolve(strict=True)
    if source.with_name(source.name + "-wal").exists() or source.with_name(source.name + "-journal").exists():
        raise ValueError("Close the legacy portal and checkpoint its database before importing.")
    migrations = (
        (Company, "coode_portal_company", ()),
        (Asset, "coode_portal_asset", ("authorized_at", "revoked_at")),
        (Observation, "coode_portal_observation", ("source_observed_at", "created_at")),
        (Alert, "coode_portal_alert", ()),
        (Report, "coode_portal_report", ()),
    )
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as legacy, SessionLocal.begin() as db:
        if db.scalar(select(func.count()).select_from(Account)):
            raise ValueError("Import into an empty portal database before any OIDC sign-ins.")
        legacy.row_factory = sqlite3.Row
        legacy.execute("BEGIN")
        users = legacy.execute("SELECT id, username, is_staff FROM auth_user").fetchall()
        for user in users:
            db.add(Account(
                id=user["id"], username=user["username"], legacy_username=user["username"],
                is_staff=bool(user["is_staff"]),
            ))
        db.flush()
        counts = {"accounts": len(users)}
        for model, table, date_columns in migrations:
            rows = legacy.execute(f"SELECT * FROM {table}").fetchall()
            for row in rows:
                values = dict(row)
                for column in date_columns:
                    values[column] = read_datetime(values[column])
                if model is Observation:
                    values["event_id"] = str(UUID(values["event_id"]))
                db.add(model(**values))
            db.flush()
            counts[model.__tablename__] = len(rows)
        return counts


def link_identity(username, issuer, subject):
    with SessionLocal.begin() as db:
        legacy = db.scalar(select(Account).where(Account.legacy_username == username))
        if legacy is None:
            raise ValueError("No imported account matches that legacy username.")
        target = db.scalar(select(Account).where(Account.issuer == issuer, Account.subject == subject))
        if legacy.subject and target is not legacy:
            raise ValueError("That legacy account already has an OIDC identity.")
        if target is not None and target is not legacy:
            if target.is_staff or db.scalar(select(Company.id).where(Company.owner_id == target.id)):
                raise ValueError("The OIDC account already has a company or operator privileges.")
            db.delete(target)
            db.flush()
        legacy.issuer, legacy.subject = issuer, subject


def grant_operator(issuer, subject):
    with SessionLocal.begin() as db:
        account = db.scalar(select(Account).where(Account.issuer == issuer, Account.subject == subject))
        if account is None:
            raise ValueError("Sign in once with that provider identity before granting access.")
        if db.scalar(select(Company.id).where(Company.owner_id == account.id)):
            raise ValueError("Use a separate OIDC account for internal operations.")
        account.is_staff = True


def list_accounts():
    with SessionLocal() as db:
        return [
            (account.id, account.username, account.legacy_username or "-", account.issuer or "-", account.subject or "-")
            for account in db.scalars(select(Account).order_by(Account.id))
        ]


def relink_identity(current_issuer, current_subject, new_issuer, new_subject):
    """Replace a verified identity link without replacing the local account."""
    new_issuer = new_issuer.strip().rstrip("/")
    issuer_url = urlsplit(new_issuer)
    if issuer_url.scheme not in {"http", "https"} or not issuer_url.hostname or len(new_issuer) > 255 or not 1 <= len(new_subject) <= 255:
        raise ValueError("Provide a valid issuer URL and subject for the verified replacement identity.")
    with SessionLocal.begin() as db:
        account = db.scalar(select(Account).where(
            Account.issuer == current_issuer, Account.subject == current_subject,
        ).with_for_update())
        if account is None:
            raise ValueError("No portal account matches the current issuer and subject.")
        existing = db.scalar(select(Account).where(Account.issuer == new_issuer, Account.subject == new_subject))
        if existing is not None and existing.id != account.id:
            raise ValueError("The replacement identity already belongs to a different portal account.")
        changed = db.execute(update(Account).where(
            Account.id == account.id, Account.issuer == current_issuer, Account.subject == current_subject,
        ).values(issuer=new_issuer, subject=new_subject))
        if not changed.rowcount:
            raise ValueError("The account identity changed. Reload it before retrying.")
