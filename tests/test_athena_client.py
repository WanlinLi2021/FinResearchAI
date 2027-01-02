import asyncio
from unittest.mock import Mock, patch
import boto3
import pytest
from botocore.stub import Stubber
from market.athena_client import AthenaPrices

TABLE = "prices_ad3ea0b02c55b2222bea"
ID = {"QueryExecutionId": "q1"}


def status(state):
    return {"QueryExecution": {"Status": {"State": state},
                               "Statistics": {"DataScannedInBytes": 123}}}


def page(*values):
    return {"ResultSet": {"ResultSetMetadata": {"ColumnInfo": [
        {"Name": "adj_close", "Type": "double"}, {"Name": "volume", "Type": "bigint"}]},
        "Rows": [{"Data": [{} if v is None else {"VarCharValue": v} for v in row]}
                 for row in values]}}


def test_pagination():
    aws = boto3.client("athena", region_name="us-east-1", aws_access_key_id="test",
                       aws_secret_access_key="test")
    with Stubber(aws) as stub:
        stub.add_response("start_query_execution", ID)
        for state in ("QUEUED", "RUNNING", "SUCCEEDED"):
            stub.add_response("get_query_execution", status(state), ID)
        stub.add_response("get_query_results", dict(page(("adj_close", "volume"),
                          ("10.5", "100")), NextToken="more"), ID)
        stub.add_response("get_query_results", page((None, "200")), dict(ID, NextToken="more"))
        with patch("market.athena_client.time.sleep"):
            result = AthenaPrices(aws, TABLE).prices("aapl", 2026)
        assert result["scanned_bytes"] == 123
        assert result["rows"] == [{"adj_close": 10.5, "volume": 100},
                                  {"adj_close": None, "volume": 200}]
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("args", [("AAPL'", 2026), ("AAPL", "2026"), ("IBM", 2026, 101)])
def test_validation(args):
    aws = Mock()
    with pytest.raises(ValueError):
        AthenaPrices(aws, TABLE).prices(*args)
    aws.start_query_execution.assert_not_called()


@pytest.mark.parametrize("state", ["FAILED", "CANCELLED"])
def test_failure(state):
    aws = Mock()
    aws.start_query_execution.return_value = ID
    aws.get_query_execution.return_value = status(state)
    with pytest.raises(RuntimeError, match=state):
        AthenaPrices(aws, TABLE).prices("aapl", 2026)
    sql = aws.start_query_execution.call_args.kwargs["QueryString"]
    assert "trade_year = '2026'" in sql and "symbol = 'AAPL'" in sql


def test_timeout():
    aws = Mock()
    aws.start_query_execution.return_value = ID
    aws.get_query_execution.return_value = status("RUNNING")
    with patch("market.athena_client.time.monotonic", side_effect=[0, 61]):
        with pytest.raises(TimeoutError):
            AthenaPrices(aws, TABLE).count()
    aws.stop_query_execution.assert_called_once_with(**ID)


def test_mcp():
    from mcp_servers.athena_server import mcp
    assert [tool.name for tool in asyncio.run(mcp.list_tools())] == ["get_market_prices"]
    with patch.object(AthenaPrices, "from_env") as create:
        create.return_value.prices.return_value = {"rows": []}
        asyncio.run(mcp.call_tool("get_market_prices", {"symbol": "IBM", "year": 2026}))
        create.return_value.prices.assert_called_once_with("IBM", 2026, 10)
