
import asyncio

import pytest

from mcp_clients.multi_server_client import (
    MultiServerClient,
    research_company
)


def test_multi_server_research():

    async def run():

        async with MultiServerClient() as client:

            report = await research_company(
                client, "DemoTech", 2025
            )

            metrics = report["financial_metrics"]

            assert metrics["gross_margin_percent"] == pytest.approx(40.0)
            assert metrics["current_ratio"] == pytest.approx(2.0)
            assert metrics["roe_percent"] == pytest.approx(15.0)

            assert len(report["research_documents"]) == 2
            assert report["data_type"] == "synthetic"

    asyncio.run(run())


def test_company_not_found():

    async def run():

        async with MultiServerClient() as client:

            report = await research_company(
                client, "UnknownCompany", 2025
            )

            assert report["status"] == "financial_data_not_found"

    asyncio.run(run())


def test_database_rejects_invalid_year():

    async def run():

        async with MultiServerClient() as client:

            with pytest.raises(RuntimeError):

                await client.call_tool(
                    "database",
                    "get_financial_statement",
                    {
                        "company": "DemoTech",
                        "fiscal_year": 9999
                    }
                )

    asyncio.run(run())


def test_parameterized_query():

    async def run():

        async with MultiServerClient() as client:

            result = await client.call_tool(
                "database",
                "get_financial_statement",
                {
                    "company": "' OR 1=1 --",
                    "fiscal_year": 2025
                }
            )

            assert result["found"] is False

            companies = await client.call_tool(
                "database",
                "list_companies"
            )

            assert "DemoTech" in companies

    asyncio.run(run())
