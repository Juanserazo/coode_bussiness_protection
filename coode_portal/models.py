"""Compatibility imports for historical migrations and scripts."""
from .domain.inventory import MAX_EVIDENCE_AGE as MAX_EVIDENCE_AGE
from .domain.inventory import Status as Status
from .infrastructure.persistence.models import Account as Account
from .infrastructure.persistence.models import Alert as Alert
from .infrastructure.persistence.models import Asset as Asset
from .infrastructure.persistence.models import CertificateResult as CertificateResult
from .infrastructure.persistence.models import Company as Company
from .infrastructure.persistence.models import ControlSelection as ControlSelection
from .infrastructure.persistence.models import Invitation as Invitation
from .infrastructure.persistence.models import Membership as Membership
from .infrastructure.persistence.models import Observation as Observation
from .infrastructure.persistence.models import PublicDiagnostic as PublicDiagnostic
from .infrastructure.persistence.models import Report as Report
from .infrastructure.persistence.models import WebAsset as WebAsset
