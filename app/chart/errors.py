from __future__ import annotations


class ChartError(Exception):
    def __init__(self, message: str, code: str = "chart_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ChartPlannerFailedError(ChartError):
    def __init__(self, detail: str) -> None:
        super().__init__(detail, code="chart_planner_failed")


class ChartPlanInvalidMappingError(ChartError):
    def __init__(self, unknown_columns: list[str]) -> None:
        super().__init__(
            f"Chart plan references unknown columns: {unknown_columns}",
            code="chart_plan_invalid_mapping",
        )
        self.unknown_columns = unknown_columns


class ChartPlannerContentFilterError(ChartError):
    def __init__(self) -> None:
        super().__init__("Content filtered during chart planning.", code="chart_content_filter")


class ChartBuilderError(ChartError):
    def __init__(self, detail: str) -> None:
        super().__init__(detail, code="chart_builder_error")
