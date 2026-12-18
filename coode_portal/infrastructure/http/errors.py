"""Translate transport and application failures to the stable HTTP error shape."""
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from ...application.problems import ProblemKind, ServiceProblem


class ApiProblem(HTTPException):
    def __init__(self, status_code: int, code: str, detail: str):
        super().__init__(status_code=status_code, detail=detail)
        self.code = code


STATUS_CODES = {
    ProblemKind.INVALID: 422,
    ProblemKind.BAD_REQUEST: 400,
    ProblemKind.UNAUTHENTICATED: 401,
    ProblemKind.FORBIDDEN: 403,
    ProblemKind.NOT_FOUND: 404,
    ProblemKind.CONFLICT: 409,
    ProblemKind.BAD_GATEWAY: 502,
    ProblemKind.UNAVAILABLE: 503,
}


async def handle_api_problem(request: Request, error: ApiProblem) -> JSONResponse:
    request.state.problem_code = error.code
    return JSONResponse(
        status_code=error.status_code, content={"code": error.code, "detail": error.detail}, headers=error.headers,
    )


async def handle_service_problem(request: Request, error: ServiceProblem) -> JSONResponse:
    request.state.problem_code = error.code
    return JSONResponse(status_code=STATUS_CODES[error.kind], content={"code": error.code, "detail": error.detail})
