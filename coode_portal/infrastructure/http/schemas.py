"""Response contracts for the public HTTP adapter."""
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, WithJsonSchema


def iso_timestamp(value: datetime) -> str:
    return value.isoformat()


Timestamp = Annotated[
    datetime, PlainSerializer(iso_timestamp, return_type=str),
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="serialization"),
]
FindingStatus = Literal["verificado", "requiere revisión", "no verificado"]
StoreStatus = Literal["applies", "discarded", "unknown"]


class ErrorResponse(BaseModel):
    code: str
    detail: str


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="allow")

    loc: list[str | int]
    msg: str
    type: str
    input: Any = None


class ValidationFailure(BaseModel):
    detail: list[ValidationIssue]


def error_responses(*statuses: int) -> dict:
    descriptions = {
        400: "Invalid request payload", 401: "Authentication required",
        403: "Access or request origin forbidden", 404: "Resource not found",
        409: "Conflict with the current resource state", 415: "JSON content type required",
        422: "Validation failed", 502: "Identity provider unavailable",
        503: "DNS verification unavailable",
    }
    return {
        status: {
            "model": ErrorResponse | ValidationFailure if status == 422 else ErrorResponse,
            "description": descriptions[status],
        }
        for status in statuses
    }


class SessionResponse(BaseModel):
    username: str
    is_staff: bool
    company: str | None
    role: Literal["owner", "viewer"] | None
    account_url: str | None


class SignOutResponse(BaseModel):
    signed_out: bool
    logout_url: str | None


class RevokedResponse(BaseModel):
    revoked: bool


class UpdatedResponse(BaseModel):
    updated: bool


class CompanyMember(BaseModel):
    id: int
    username: str


class InvitationSummary(BaseModel):
    id: int
    expires_at: Timestamp


class InvitationResponse(BaseModel):
    code: str
    expires_at: Timestamp


class TeamResponse(BaseModel):
    members: list[CompanyMember]
    invitations: list[InvitationSummary]


class DnsChallenge(BaseModel):
    name: str
    value: str


class CertificateResponse(BaseModel):
    status: FindingStatus
    evidence: str
    action: str
    verification: str
    reason_code: str
    observed_at: Timestamp
    report_url: str


class SelectionResponse(BaseModel):
    controls: list[str]
    mode: Literal["once", "watch"]
    confirmed_at: Timestamp
    certificate_result: CertificateResponse | None


class DomainResponse(BaseModel):
    id: int
    hostname: str
    verified_at: Timestamp | None
    revoked_at: Timestamp | None
    certificate_history: list[CertificateResponse]
    challenge: DnsChallenge | None
    selection: SelectionResponse | None


class DiagnosticFinding(BaseModel):
    control: Literal["MX", "SPF", "DMARC", "TLS", "HTTPS"]
    estado: FindingStatus
    evidencia: str
    accion: str
    verificacion: str
    control_id: Literal["mx", "spf", "dmarc", "tls", "https"]
    objetivo: str | None
    codigo_motivo: str | None


class DiagnosticResponse(BaseModel):
    id: int
    observed_at: Timestamp
    dominio: str
    sitio: str
    fecha_utc: str
    hallazgos: list[DiagnosticFinding]
    report_url: str


class StoreObservation(BaseModel):
    id: int
    version: str
    observed_at: Timestamp
    created_at: Timestamp
    status: StoreStatus
    status_label: str
    reason: str
    expired: bool
    report_url: str


class StoreSummary(BaseModel):
    id: int
    name: str
    company: str
    scenario: str
    authorized_at: Timestamp
    revoked: bool
    latest: StoreObservation | None


class StoreAlert(BaseModel):
    opened_version: str
    closed_version: str | None


VersionText = Annotated[str, Field(min_length=1, max_length=128)]


class WooCommercePlugin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=240)
    name: str = Field(min_length=1, max_length=240)
    version: VersionText | None = None


class WooCommerceVersions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    php_version: VersionText
    wordpress_version: VersionText
    woocommerce_version: VersionText
    active_plugins: list[WooCommercePlugin] = Field(max_length=500)


class WooCommerceTrialResult(BaseModel):
    notice_id: str
    revision: int
    status: StoreStatus
    label: str
    action: str
    version: str
    test_only: Literal[True]


class WooCommerceInventoryResponse(WooCommerceVersions):
    id: int
    observed_at: Timestamp
    evaluation: WooCommerceTrialResult | None = None
    report_url: str | None = None


class WooCommerceReceipt(BaseModel):
    observation: int


class WooCommerceReportSummary(BaseModel):
    observed_at: Timestamp
    label: str
    report_url: str


class StoreDetail(StoreSummary):
    can_manage: bool
    history: list[StoreObservation]
    alerts: list[StoreAlert]
    woocommerce_inventory: WooCommerceInventoryResponse | None = None
    woocommerce_reports: list[WooCommerceReportSummary] = Field(default_factory=list)


class StoreConnection(BaseModel):
    id: int
    token: str | None
    ingest_url: str


class InventoryResponse(BaseModel):
    observation: int
    status: StoreStatus
    component: str


class OperationsDomain(DomainResponse):
    company: str


class OperationsResponse(BaseModel):
    companies: list[str]
    open_alerts: int
    assets: list[StoreSummary]
    web_assets: list[OperationsDomain]
