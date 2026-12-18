"""The application capabilities exposed to inbound adapters."""
from dataclasses import dataclass

from .companies import Companies
from .diagnostics import Diagnostics
from .domains import Domains
from .identity import Authentication
from .inventory import Operations, Stores


@dataclass(frozen=True)
class Services:
    auth: Authentication
    companies: Companies
    domains: Domains
    diagnostics: Diagnostics
    stores: Stores
    operations: Operations
