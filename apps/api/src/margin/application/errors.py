class Problem(Exception):
    def __init__(self, status: int, message: str, details: list[str] | None = None):
        self.status = status
        self.message = message
        self.details = details or []
