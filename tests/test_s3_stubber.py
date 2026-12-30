import boto3
from botocore.stub import Stubber


def test_put_object_success_with_stubber():

    # Step 1: Create a real boto3 client
    s3_client = boto3.client(
        "s3",
        region_name="ca-central-1",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
    )

    # Step 2: Create a Stubber
    stubber = Stubber(s3_client)

    # Step 3: Define expected request parameters
    expected_params = {
        "Bucket": "finresearch-test-bucket",
        "Key": "market/AAPL/2026-12-28.json",
        "Body": b'{"close": 250.00}',
        "ContentType": "application/json",
        "IfNoneMatch": "*",
    }

    # Step 4: Define simulated AWS response
    service_response = {
        "ETag": '"mock-etag-123"',
        "ResponseMetadata": {
            "HTTPStatusCode": 200
        },
    }

    # Step 5: Register the expected API call
    stubber.add_response(
        "put_object",
        service_response,
        expected_params,
    )

    # Step 6: Activate Stubber and execute the API call
    with stubber:

        response = s3_client.put_object(
            Bucket="finresearch-test-bucket",
            Key="market/AAPL/2026-12-28.json",
            Body=b'{"close": 250.00}',
            ContentType="application/json",
            IfNoneMatch="*",
        )

        # Step 7: Verify response
        assert response["ETag"] == '"mock-etag-123"'
        assert response["ResponseMetadata"]["HTTPStatusCode"] == 200

        # Step 8: Verify all expected calls were made
        stubber.assert_no_pending_responses()