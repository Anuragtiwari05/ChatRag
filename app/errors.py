# errors.py
# One error type for "the user gave us something we can't process".
# main.py turns it into an HTTP response, so the message reaches the screen as is.
# Messages say what went wrong and how to fix it, because the frontend shows them.


class IngestError(Exception):
    """A problem with a video or article that the user can understand and fix."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
