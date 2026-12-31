from __future__ import annotations

import hashlib
import json
import time

from datetime import datetime
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError


class S3Storage:

    def __init__(
        self,
        s3_client: Any,
        bucket_name: str,
    ) -> None:

        if not bucket_name.strip():
            raise ValueError("Bucket name cannot be empty.")

        self.s3_client = s3_client
        self.bucket_name = bucket_name


    @staticmethod
    def build_market_key(
        layer: str,
        symbol: str,
        filename: str,
    ) -> str:

        if layer not in {"raw", "reports"}:
            raise ValueError(
                f"Unsupported data layer: {layer}"
            )

        symbol = symbol.strip().upper()

        if not symbol or "/" in symbol or "\\" in symbol:
            raise ValueError("Invalid symbol.")

        if Path(filename).name != filename:
            raise ValueError("Invalid filename.")

        timestamp = datetime.strptime(
            filename,
            "%Y%m%dT%H%M%S%fZ.json",
        )

        return (
            f"{layer}/market/"
            f"symbol={symbol}/"
            f"year={timestamp:%Y}/"
            f"month={timestamp:%m}/"
            f"day={timestamp:%d}/"
            f"{filename}"
        )


    def upload_json_file(
        self,
        file_path: Path,
        key: str,
    ) -> str:

        file_path = Path(file_path)

        if not file_path.is_file():
            raise FileNotFoundError(file_path)

        if file_path.suffix.lower() != ".json":
            raise ValueError("Only JSON files are supported.")

        content = file_path.read_bytes()

        # Validate JSON before uploading
        json.loads(content)

        checksum = hashlib.sha256(content).hexdigest()

        for attempt in range(3):

            try:
                self.s3_client.put_object(
                    Bucket=self.bucket_name,
                    Key=key,
                    Body=content,
                    ContentType="application/json",
                    Metadata={
                        "sha256": checksum,
                    },
                    IfNoneMatch="*",
                )

                return "uploaded"

            except ClientError as exc:

                status = exc.response[
                    "ResponseMetadata"
                ]["HTTPStatusCode"]

                if status == 409 and attempt < 2:
                    time.sleep(0.2 * (2 ** attempt))
                    continue

                if status == 412:
                    return self._check_existing_object(
                        key=key,
                        checksum=checksum,
                    )

                raise

        raise RuntimeError("Upload retry limit reached.")


    def _check_existing_object(
        self,
        key: str,
        checksum: str,
    ) -> str:

        response = self.s3_client.head_object(
            Bucket=self.bucket_name,
            Key=key,
        )

        existing_checksum = response.get(
            "Metadata", {}
        ).get("sha256")

        if existing_checksum == checksum:
            return "skipped"

        raise ValueError(
            f"Object already exists with different "
            f"or missing checksum: {key}"
        )