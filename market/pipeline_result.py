"""Structured execution results for the market ETL pipeline."""

from dataclasses import asdict, dataclass
from enum import Enum


class PipelineStatus(str, Enum):
    """Possible pipeline execution statuses."""

    SUCCESS = "SUCCESS"
    PARTIAL_FAILURE = "PARTIAL_FAILURE"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True)
class PipelineResult:
    """Immutable summary of a successful ETL execution."""

    run_id: str
    symbol: str
    source: str
    fetched_at: str

    valid_rows: int
    rejected_rows: int
    database_rows: int

    first_date: str
    latest_date: str
    latest_close: float

    duration_ms: float

    status: PipelineStatus = PipelineStatus.SUCCESS

    def to_dict(self) -> dict:
        """Convert the result into a JSON-compatible dictionary."""

        result = asdict(self)

        result["status"] = self.status.value

        return result