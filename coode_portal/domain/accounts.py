"""Provider-independent identities and access within a company."""
from dataclasses import dataclass
from typing import Literal

from .tokens import source_digest


@dataclass(frozen=True)
class ProviderIdentity:
    issuer: str
    subject: str
    username: str


@dataclass(frozen=True)
class Actor:
    id: int
    username: str
    issuer: str
    subject: str
    is_staff: bool

    @property
    def session_binding(self) -> str:
        return source_digest(self.issuer + "\0" + self.subject)


@dataclass(frozen=True)
class Company:
    id: int
    owner_id: int
    name: str

    def role_for(self, actor: Actor) -> Literal["owner", "viewer"]:
        return "owner" if self.owner_id == actor.id else "viewer"
