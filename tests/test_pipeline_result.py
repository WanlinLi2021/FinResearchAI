"""Tests for structured pipeline execution results."""

import json

from dataclasses import FrozenInstanceError

import pytest

from market.pipeline_result import (
    PipelineResult,
    PipelineStatus,
)


@pytest.fixture
def result():

    return PipelineResult(
        run_id="20261229T143012123456Z",
        symbol="IBM",
        source="alpha_vantage",
        fetched_at="2026-12-29T14:30:12+00:00",
        valid_rows=100,
        rejected_rows=2,
        database_rows=100,
        first_date="2026-08-06",
        latest_date="2026-12-28",
        latest_close=284.53,
        duration_ms=852.31,
    )


def test_pipeline_result_default_status(result):

    assert result.status == PipelineStatus.SUCCESS


def test_pipeline_result_to_dict(result):

    data = result.to_dict()

    assert isinstance(data, dict)

    assert data["symbol"] == "IBM"
    assert data["valid_rows"] == 100
    assert data["rejected_rows"] == 2
    assert data["database_rows"] == 100
    assert data["status"] == "SUCCESS"
    assert data["duration_ms"] == 852.31


def test_pipeline_result_json_serialization(result):

    serialized = json.dumps(result.to_dict())

    restored = json.loads(serialized)

    assert restored["symbol"] == "IBM"
    assert restored["status"] == "SUCCESS"
    assert restored["latest_close"] == 284.53


def test_pipeline_result_immutable(result):

    with pytest.raises(FrozenInstanceError):

        result.valid_rows = 999


def test_pipeline_status_values():

    assert PipelineStatus.SUCCESS.value == "SUCCESS"

    assert (
        PipelineStatus.PARTIAL_FAILURE.value
        == "PARTIAL_FAILURE"
    )

    assert PipelineStatus.FAILED.value == "FAILED"

    assert PipelineStatus.SKIPPED.value == "SKIPPED"