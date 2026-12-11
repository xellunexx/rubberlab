"""Domain and application error types."""


class RubberlabError(Exception):
    """Structured error mapped to CLI exit code 2 and JSON error payload."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
