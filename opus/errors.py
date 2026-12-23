"""Application-specific errors exposed as safe API responses."""


class OPUSException(Exception):
    """Base class for expected application errors."""


class ValidationError(OPUSException):
    """Raised when input does not satisfy the domain contract."""


class NotFoundError(OPUSException):
    """Raised when a requested record does not exist."""


class ConflictError(OPUSException):
    """Raised when a requested state transition is not allowed."""


class PayloadTooLargeError(OPUSException):
    """Raised when an HTTP request exceeds the configured body limit."""
