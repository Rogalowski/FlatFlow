"""API errors: an HTTP status plus a stable machine-readable ``code`` the frontend translates."""

from ninja.errors import HttpError

DEFAULT_CODES = {
    400: "bad_request",
    401: "not_authenticated",
    403: "forbidden",
    404: "not_found",
    429: "rate_limited",
}


class ApiError(HttpError):
    """Domain error raised from services and endpoints: ``ApiError(409, "room_occupied", "...")``.

    ``code`` is part of the API contract (never rename one); ``detail`` is English, for developers.
    """

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(status_code, detail)
        self.code = code


def error_code(exc: HttpError) -> str:
    """Code for any HttpError, including Ninja's own (401 from auth, 403 from its CSRF check)."""
    if isinstance(exc, ApiError):
        return exc.code
    if exc.status_code == 403 and exc.message.startswith("CSRF"):
        return "csrf_failed"
    return DEFAULT_CODES.get(exc.status_code, "error")
