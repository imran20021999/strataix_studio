"""Failures of one flow step, with a message that is safe to show the user."""


class FlowStepError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class NeedsReview(FlowStepError):
    """A tool call may or may not have happened, so a person has to check before anything else."""


class RunInterrupted(Exception):
    """This worker must stop working on the run without recording a result of its own.

    `reason` is "shutdown", "cancelled" or "lost_lease".
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
