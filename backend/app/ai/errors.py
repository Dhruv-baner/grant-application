class AIError(Exception):
    """Base for everything that can go wrong with the AI. The message is safe to show to a consultant."""
    code = "ai_error"

    def __init__(self, message: str, reasons: list[str] | None = None):
        super().__init__(message)
        self.message = message
        self.reasons = reasons or []


class AIUnavailable(AIError):
    code = "ai_unavailable"


class AIFailed(AIError):
    """The service could not be reached or refused the request."""
    code = "ai_failed"


class AIRejected(AIError):
    """The AI answered, but its answer failed our checks twice, so we threw it away."""
    code = "ai_rejected"


class OutputProblem(ValueError):
    """Raised inside a task's validator. Triggers one retry that tells the model what was wrong."""

    def __init__(self, reasons: list[str] | str):
        self.reasons = [reasons] if isinstance(reasons, str) else list(reasons)
        super().__init__("; ".join(self.reasons))
