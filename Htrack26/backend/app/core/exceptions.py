"""Domain errors raised by services.

Services stay HTTP-agnostic: they raise these, and a single handler in
app.main turns them into ``{"detail": message}`` responses.
"""


class AppError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class BadRequestError(AppError):
    status_code = 400


class UnauthorizedError(AppError):
    status_code = 401


class ForbiddenError(AppError):
    status_code = 403


class NotFoundError(AppError):
    status_code = 404


class ConflictError(AppError):
    status_code = 409


class PayloadTooLargeError(AppError):
    status_code = 413


class UnprocessableError(AppError):
    status_code = 422


class InternalError(AppError):
    status_code = 500


class ServiceUnavailableError(AppError):
    status_code = 503


def ensure_found[T](value: T | None, message: str) -> T:
    """Return ``value`` or raise NotFoundError when it is None."""
    if value is None:
        raise NotFoundError(message)
    return value
