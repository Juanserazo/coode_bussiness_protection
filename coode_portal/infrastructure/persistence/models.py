"""SQLAlchemy mappings for the existing portal database."""
from sqlalchemy import Boolean, ForeignKey, Index, JSON, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...domain.inventory import MAX_EVIDENCE_AGE
from .database import Base, UtcDateTime, utc_now


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("issuer", "subject", name="account_oidc_identity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(150))
    legacy_username: Mapped[str | None] = mapped_column(String(150), unique=True)
    issuer: Mapped[str | None] = mapped_column(String(255))
    subject: Mapped[str | None] = mapped_column(String(255))
    is_staff: Mapped[bool] = mapped_column(Boolean, default=False)


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), unique=True)
    name: Mapped[str] = mapped_column(String(120))


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    company: Mapped[Company] = relationship()
    name: Mapped[str] = mapped_column(String(120))
    authorized_at = mapped_column(UtcDateTime, default=utc_now, nullable=False)
    revoked_at = mapped_column(UtcDateTime)
    scenario: Mapped[str] = mapped_column(String(12), default="")
    source_key_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    observations: Mapped[list["Observation"]] = relationship(
        back_populates="asset", order_by=lambda: (Observation.source_observed_at.desc(), Observation.id.desc()),
    )


class WooCommerceInventory(Base):
    __tablename__ = "woocommerce_inventory"
    __table_args__ = (UniqueConstraint("asset_id", "event_id", name="unique_woocommerce_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    event_id: Mapped[str] = mapped_column(String(36))
    observed_at = mapped_column(UtcDateTime, nullable=False)
    received_at = mapped_column(UtcDateTime, default=utc_now, nullable=False)
    data: Mapped[dict] = mapped_column(JSON)
    evaluation: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    report: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True, deferred_raiseload=True)


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (UniqueConstraint("asset_id", "event_id", name="unique_source_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    asset: Mapped[Asset] = relationship(back_populates="observations")
    event_id: Mapped[str] = mapped_column(String(36))
    version: Mapped[str] = mapped_column(String(32))
    source_observed_at = mapped_column(UtcDateTime, nullable=False)
    created_at = mapped_column(UtcDateTime, default=utc_now, nullable=False)
    status: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str] = mapped_column(String(240))

    @property
    def evidence_expired(self):
        return utc_now() - self.source_observed_at > MAX_EVIDENCE_AGE


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    opened_by_id: Mapped[int] = mapped_column(ForeignKey("observations.id"), unique=True)
    closed_by_id: Mapped[int | None] = mapped_column(ForeignKey("observations.id"), unique=True)
    opened_by: Mapped[Observation] = relationship(foreign_keys=[opened_by_id])
    closed_by: Mapped[Observation | None] = relationship(foreign_keys=[closed_by_id])


Index(
    "one_open_alert", Alert.asset_id, unique=True,
    sqlite_where=Alert.closed_by_id.is_(None), postgresql_where=Alert.closed_by_id.is_(None),
)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("observations.id"), unique=True)
    pdf: Mapped[bytes] = mapped_column(LargeBinary)


class Membership(Base):
    __tablename__ = "company_memberships"

    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)


class Invitation(Base):
    __tablename__ = "company_invitations"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at = mapped_column(UtcDateTime, nullable=False)
    redeemed_at = mapped_column(UtcDateTime)


class WebAsset(Base):
    __tablename__ = "web_assets"
    __table_args__ = (UniqueConstraint("company_id", "hostname", name="company_web_hostname"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    hostname: Mapped[str] = mapped_column(String(230))
    proof: Mapped[str] = mapped_column(String(64))
    authorized_at = mapped_column(UtcDateTime, default=utc_now, nullable=False)
    verified_at = mapped_column(UtcDateTime)
    revoked_at = mapped_column(UtcDateTime)


class ControlSelection(Base):
    __tablename__ = "web_control_selections"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("web_assets.id"), index=True)
    confirmed_by_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    controls: Mapped[list[str]] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(5))
    confirmed_at = mapped_column(UtcDateTime, default=utc_now, nullable=False)


    certificate_result: Mapped["CertificateResult | None"] = relationship(lazy="joined")


class CertificateResult(Base):
    __tablename__ = "web_certificate_results"

    selection_id: Mapped[int] = mapped_column(ForeignKey("web_control_selections.id"), primary_key=True)
    observed_at = mapped_column(UtcDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(20))
    evidence: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    verification: Mapped[str] = mapped_column(Text)
    reason_code: Mapped[str] = mapped_column(String(48))
    pdf: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class PublicDiagnostic(Base):
    __tablename__ = "public_diagnostics"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    observed_at = mapped_column(UtcDateTime, nullable=False)
    data: Mapped[dict] = mapped_column(JSON)
    pdf: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
