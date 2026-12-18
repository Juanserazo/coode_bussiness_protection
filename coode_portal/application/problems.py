"""Failures the application can report through any transport."""
from enum import StrEnum


class ProblemKind(StrEnum):
    INVALID = "invalid"
    BAD_REQUEST = "bad_request"
    UNAUTHENTICATED = "unauthenticated"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    BAD_GATEWAY = "bad_gateway"
    UNAVAILABLE = "unavailable"


class ServiceProblem(Exception):
    def __init__(self, kind: ProblemKind, code: str, detail: str):
        super().__init__(detail)
        self.kind = kind
        self.code = code
        self.detail = detail
