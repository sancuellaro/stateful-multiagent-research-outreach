"""Agent policy control-flow errors (never swallow silently)."""

from __future__ import annotations


class RunPolicyError(RuntimeError):
    """Base class for policy-driven run termination."""

    def __init__(self, *, status: str, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class RunPausedError(RunPolicyError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(status="paused", code=code, message=message)


class RunAbortedError(RunPolicyError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(status="aborted", code=code, message=message)


class BudgetExceededError(RunPolicyError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(status="budget_exceeded", code=code, message=message)


class RunValidationError(RunPolicyError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(status="failed", code=code, message=message)
