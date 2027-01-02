# Step 11 | LangGraph governance

Apply after Step 10. Use the existing Conda environment with jsonschema>=4.
The graph expects text messages and trusted tools from the custom MCP adapter.
Use one fresh graph per invocation and keep tracing off for sensitive work.

- build and check use the Step 10 environment. Check never calls the LLM.
- demo runs the model with no research server.
- review is an opt-in paid synthetic OpenAI demo. It asks the operator
  for APPROVE security_test on the host before obtaining AWS credentials.
  One exact research read is permitted in the CLI run. No auto-retry.
- research remains a trusted operator metadata command, outside the LLM path.
  Neither this command nor raw MCP calls nor other adapters are covered by
  the graph policy. Do not expose them as a public API.

Tests exercise the graph with a scripted model. Approval is local preauthorization,
not an authenticated reviewer service or a durable one-use token. A trusted
caller can construct another graph. No production document release is enabled.
Rules screen common text patterns and fail closed on non-text content.
They can miss obfuscation and flag benign examples. Budget defaults are four
calls per turn, ten per graph history. The CLI uses a separate recursion limit.
Tool results are screened before the next model call, after the tool runs.
No new IAM policy or network permissions are required.
