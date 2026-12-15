class ServiceError(Exception):
    """Base class; carries an HTTP status for the API layer."""
    status_code = 400

    def __init__(self, message: str, status_code: int | None = None, code: str = "error"):
        super().__init__(message)
        if status_code:
            self.status_code = status_code
        self.code = code


class NotFound(ServiceError):
    status_code = 404

    def __init__(self, message: str, code: str = "not_found"):
        super().__init__(message, 404, code)


class DataUnavailable(ServiceError):
    """The request is valid but the data/model needed has not been ingested/trained."""

    def __init__(self, message: str, code: str = "data_unavailable"):
        super().__init__(message, 409, code)
