# FinResearch AI

An MCP-enabled, cloud-native financial research and multi-agent system.

## Project Objectives

- Develop reusable MCP servers for financial analysis, web search, and data retrieval.
- Integrate MCP tools with LangGraph multi-agent workflows.
- Deploy containerized AI applications on AWS.
- Implement security, observability, evaluation, and CI/CD.

## Current Implementation — Day 1

- Finance MCP Server
- Financial ratio calculation tools
- MCP resources and reusable prompts
- Python MCP client using stdio transport
- Financial calculation unit tests

## Technology Stack

Python, Model Context Protocol (MCP), Pytest.

Planned integrations: LangGraph, Amazon Bedrock, ECS Fargate, S3, Lambda, and CloudWatch.

## Getting Started

Install dependencies:

`pip install -r requirements.txt`

Run the MCP client:

`python -m mcp_clients.test_client`

Run unit tests:

`python -m pytest tests -v`

Launch Inspector:

`npx -y @modelcontextprotocol/inspector`

## Disclaimer

This project currently uses synthetic financial data for educational and software engineering purposes. It does not provide investment advice.
