from datetime import date

from pydantic import Field, model_validator

from app.models.base import RequestModel


class DiagnosticResultCreate(RequestModel):
    test_name: str = Field(min_length=1, max_length=100)
    # How the report printed the name, when it differs from test_name ("Hb").
    reported_name: str | None = Field(default=None, max_length=100)
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=40)
    test_date: date
    report_id: int | None = None
    reference_low: float | None = Field(default=None, allow_inf_nan=False)
    reference_high: float | None = Field(default=None, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_reference_range(self):
        if (
            self.reference_low is not None
            and self.reference_high is not None
            and self.reference_low > self.reference_high
        ):
            raise ValueError("The reference minimum must be at or below the maximum.")
        return self


class DiagnosticResultBatch(RequestModel):
    """Every value the patient checked on the review screen, saved together."""

    report_id: int | None = None
    results: list[DiagnosticResultCreate] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def same_report(self):
        for result in self.results:
            if result.report_id is not None and result.report_id != self.report_id:
                raise ValueError("Every value must belong to the same report.")
        return self
