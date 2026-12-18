"""Compatibility imports for the database and migration entry points."""
from .infrastructure.persistence.database import Base as Base
from .infrastructure.persistence.database import DATABASE_URL as DATABASE_URL
from .infrastructure.persistence.database import ROOT as ROOT
from .infrastructure.persistence.database import SessionLocal as SessionLocal
from .infrastructure.persistence.database import UtcDateTime as UtcDateTime
from .infrastructure.persistence.database import engine as engine
from .infrastructure.persistence.database import portal_engine as portal_engine
from .infrastructure.persistence.database import session as session
from .infrastructure.persistence.database import utc_now as utc_now
