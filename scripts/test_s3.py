import os

from pathlib import Path

import boto3

from market.s3_storage import S3Storage


def main() -> None:

    bucket_name = os.environ["BUCKET_NAME"]

    session = boto3.Session(
        profile_name="finresearch"
    )

    s3_client = session.client("s3")

    storage = S3Storage(
        s3_client=s3_client,
        bucket_name=bucket_name,
    )

    symbol = "IBM"

    filename = "20261227T062626008519Z.json"

    for layer in ("raw", "reports"):

        file_path = (
            Path("data")
            / "market"
            / layer
            / symbol
            / filename
        )

        key = storage.build_market_key(
            layer=layer,
            symbol=symbol,
            filename=filename,
        )

        result = storage.upload_json_file(
            file_path=file_path,
            key=key,
        )

        print(f"Layer: {layer}")
        print(f"Status: {result}")
        print(f"S3 URI: s3://{bucket_name}/{key}")
        print("-" * 60)


if __name__ == "__main__":
    main()