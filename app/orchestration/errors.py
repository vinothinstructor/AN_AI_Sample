from __future__ import annotations


class OrchestrationError(Exception):
    code: str = "orchestration_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class PipelineError(OrchestrationError):
    code = "pipeline_error"
