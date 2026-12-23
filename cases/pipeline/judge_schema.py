"""Strict judge output and consistency rules."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Criterion = Literal["realism", "semantic_consistency", "information_sufficiency", "benchmark_fairness"]



class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)



class Assessment(StrictModel):
    score: int = Field(ge=0, le=2)
    motivation: str = Field(min_length=1, max_length=400)



class Assessments(StrictModel):
    realism: Assessment
    semantic_consistency: Assessment
    information_sufficiency: Assessment
    benchmark_fairness: Assessment



class Finding(StrictModel):
    criterion: Criterion
    severity: Literal["flag", "repair"]
    location: str = Field(pattern=r"^/case/")
    evidence: str = Field(min_length=1, max_length=400)
    motivation: str = Field(min_length=1, max_length=400)
    resolution: str = Field(min_length=1, max_length=400)



class Judgment(StrictModel):
    verdict: Literal["pass", "flag", "repair"]
    assessments: Assessments
    findings: list[Finding]

    @model_validator(mode="after")
    def check_verdict(self) -> "Judgment":
        for criterion, assessment in self.assessments:
            severities = [finding.severity for finding in self.findings if finding.criterion == criterion]
            expected_score = 0 if "repair" in severities else 1 if severities else 2
            if assessment.score != expected_score:
                raise ValueError(f"Score for {criterion} must be {expected_score} to match its findings.")
        scores = [assessment.score for _, assessment in self.assessments]
        expected_verdict = "repair" if 0 in scores else "flag" if 1 in scores else "pass"
        if self.verdict != expected_verdict:
            raise ValueError(f"Verdict must be {expected_verdict} to match the scores.")
        return self
