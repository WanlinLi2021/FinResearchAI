import hashlib

from unittest.mock import MagicMock, patch

import pytest

from botocore.exceptions import ClientError

from market.s3_storage import S3Storage


@pytest.fixture
def mock_s3_client():
    return MagicMock()


@pytest.fixture
def storage(mock_s3_client):
    return S3Storage(
        s3_client=mock_s3_client,
        bucket_name="test-finresearch-bucket",
    )


@pytest.fixture
def sample_file(tmp_path):
    file_path = tmp_path / "20261227T062626008519Z.json"

    file_path.write_text(
        '{"symbol": "IBM", "price": 250.0}',
        encoding="utf-8",
    )

    return file_path


def test_build_market_key():

    key = S3Storage.build_market_key(
        layer="raw",
        symbol="ibm",
        filename="20261227T062626008519Z.json",
    )

    expected = (
        "raw/market/"
        "symbol=IBM/"
        "year=2026/"
        "month=12/"
        "day=27/"
        "20261227T062626008519Z.json"
    )

    assert key == expected


def test_invalid_layer():

    with pytest.raises(ValueError):

        S3Storage.build_market_key(
            layer="private",
            symbol="IBM",
            filename="20261227T062626008519Z.json",
        )

def test_invalid_symbol():

    with pytest.raises(ValueError):

        S3Storage.build_market_key(
            layer="raw",
            symbol="IBM/AAPL",
            filename="20261227T062626008519Z.json",
        )


def test_invalid_filename():

    with pytest.raises(ValueError):

        S3Storage.build_market_key(
            layer="raw",
            symbol="IBM",
            filename="invalid.json",
        )


def test_upload_success(
    storage,
    mock_s3_client,
    sample_file,
):

    key = "raw/market/IBM.json"

    result = storage.upload_json_file(
        file_path=sample_file,
        key=key,
    )

    content = sample_file.read_bytes()

    expected_checksum = hashlib.sha256(
        content
    ).hexdigest()

    assert result == "uploaded"

    mock_s3_client.put_object.assert_called_once_with(
        Bucket="test-finresearch-bucket",
        Key=key,
        Body=content,
        ContentType="application/json",
        Metadata={
            "sha256": expected_checksum,
        },
        IfNoneMatch="*",
    )

    mock_s3_client.head_object.assert_not_called()


def make_client_error(
    status_code: int,
    error_code: str,
) -> ClientError:

    return ClientError(
        error_response={
            "Error": {
                "Code": error_code,
                "Message": "Simulated AWS error",
            },
            "ResponseMetadata": {
                "HTTPStatusCode": status_code,
            },
        },
        operation_name="PutObject",
    )

def test_duplicate_upload_skipped(
    storage,
    mock_s3_client,
    sample_file,
):

    checksum = hashlib.sha256(
        sample_file.read_bytes()
    ).hexdigest()

    mock_s3_client.put_object.side_effect = (
        make_client_error(
            412,
            "PreconditionFailed",
        )
    )

    mock_s3_client.head_object.return_value = {
        "Metadata": {
            "sha256": checksum,
        }
    }

    result = storage.upload_json_file(
        file_path=sample_file,
        key="raw/market/IBM.json",
    )

    assert result == "skipped"

    mock_s3_client.put_object.assert_called_once()

    mock_s3_client.head_object.assert_called_once_with(
        Bucket="test-finresearch-bucket",
        Key="raw/market/IBM.json",
    )

def test_duplicate_upload_conflict(
    storage,
    mock_s3_client,
    sample_file,
):

    mock_s3_client.put_object.side_effect = (
        make_client_error(
            412,
            "PreconditionFailed",
        )
    )

    mock_s3_client.head_object.return_value = {
        "Metadata": {
            "sha256": "different_checksum",
        }
    }

    with pytest.raises(
        ValueError,
        match="different or missing checksum",
    ):

        storage.upload_json_file(
            file_path=sample_file,
            key="raw/market/IBM.json",
        )

    mock_s3_client.put_object.assert_called_once()


def test_access_denied(
    storage,
    mock_s3_client,
    sample_file,
):

    mock_s3_client.put_object.side_effect = (
        make_client_error(
            403,
            "AccessDenied",
        )
    )

    with pytest.raises(ClientError) as exc_info:

        storage.upload_json_file(
            file_path=sample_file,
            key="raw/market/IBM.json",
        )

    assert (
        exc_info.value.response["Error"]["Code"]
        == "AccessDenied"
    )

    mock_s3_client.put_object.assert_called_once()

    mock_s3_client.head_object.assert_not_called()

@patch("market.s3_storage.time.sleep")
def test_retry_then_success(
    mock_sleep,
    storage,
    mock_s3_client,
    sample_file,
):

    mock_s3_client.put_object.side_effect = [
        make_client_error(
            409,
            "ConditionalRequestConflict",
        ),
        {},
    ]

    result = storage.upload_json_file(
        file_path=sample_file,
        key="raw/market/IBM.json",
    )

    assert result == "uploaded"

    assert mock_s3_client.put_object.call_count == 2

    mock_sleep.assert_called_once_with(0.2)


@patch("market.s3_storage.time.sleep")
def test_retry_exhausted(
    mock_sleep,
    storage,
    mock_s3_client,
    sample_file,
):

    mock_s3_client.put_object.side_effect = (
        make_client_error(
            409,
            "ConditionalRequestConflict",
        )
    )

    with pytest.raises(ClientError):

        storage.upload_json_file(
            file_path=sample_file,
            key="raw/market/IBM.json",
        )

    assert mock_s3_client.put_object.call_count == 3

    assert mock_sleep.call_count == 2

def test_missing_file(
    storage,
    mock_s3_client,
    tmp_path,
):

    missing_file = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError):

        storage.upload_json_file(
            file_path=missing_file,
            key="raw/market/IBM.json",
        )

    mock_s3_client.put_object.assert_not_called()

def test_invalid_json(
    storage,
    mock_s3_client,
    tmp_path,
):

    invalid_file = tmp_path / "invalid.json"

    invalid_file.write_text(
        '{"symbol": "IBM",}',
        encoding="utf-8",
    )

    with pytest.raises(ValueError):

        storage.upload_json_file(
            file_path=invalid_file,
            key="raw/market/IBM.json",
        )

    mock_s3_client.put_object.assert_not_called()


def test_unsupported_file_type(
    storage,
    mock_s3_client,
    tmp_path,
):

    file_path = tmp_path / "data.csv"

    file_path.write_text(
        "symbol,price\nIBM,250",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):

        storage.upload_json_file(
            file_path=file_path,
            key="raw/market/IBM.csv",
        )

    mock_s3_client.put_object.assert_not_called()