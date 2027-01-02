# Step 14 | Bedrock Converse and provider switching

[Operations](agent_runtime.md) · [Nova Micro](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html) · [Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html) · [Pricing](https://aws.amazon.com/bedrock/pricing/)

## Boundaries

The trusted launcher selects a provider. OpenAI is the default for demo and
review. Only the isolated launcher forwards FINRESEARCH_PROVIDER. The bare
agents.run_agent CLI keeps OpenAI. An unknown provider aborts and neither
backend retries on another provider. Rebuild the Docker image before testing.
The current Agent is application-managed LangGraph with MCP. There is no
Bedrock managed agent, Knowledge Base, training job or provisioned throughput.

Nova Micro uses amazon.nova-micro-v1:0 in us-east-1 only. The AWS_REGION
variable still names the existing S3 region. Synthetic input and retrieved
evidence may leave Canada. Confirm data handling requirements before use.
The adapter handles text and tool calls only. It implements bind_tools and
ainvoke. Consecutive tool results share one user turn. The graph retains
argument validation, local approval, output checks and the existing budgets.

## Offline first

    python ci/security.py
    python -m isolated.launch build

The CI suite adds 21 tests. A Botocore Stubber checks a Converse request.
The three stdio servers and in-memory research server run against
scripted decisions and fake data. This cannot establish live AWS access.

## Restore and inspect

Use the trusted workstation and Step 13 environment. FINRESEARCH_ACCOUNT_ID
must be the trusted account. The probe also needs AWS_REGION and BUCKET_NAME
for the existing launcher, but no S3 fixture, OpenAI key or S3 read.
The optional guardrail variables below must be set before preview if used.

    python -m isolated.bedrock_access

This host-only preview uses ostrich for read-only STS, Bedrock and IAM checks.
It requires the expected role, ACTIVE model and ON_DEMAND support. This checks
catalog metadata, not quotas, organization policies or actual inference.
If preflight fails, stop and investigate. Do not automatically broaden access,
switch to cross-region inference or substitute another model.

## Explicit role change

Review the rendered JSON first. Only run the following if the account,
default project and target are correct.

    python -m isolated.bedrock_access --apply

Creates FinResearchNovaMicroV1 on finresearch-agent. The existing S3 policy
remains unchanged. Existing differences abort before writing. IAM reads
and writes are separate calls, so avoid concurrent changes. All sessions
of this role can gain the permission, not only the demo. The new Allow is
scoped to InvokeModel on this model and the account default project.
InvokeModel also permits direct model invocation. This policy is not an
account-wide ceiling. There is no streaming or cross-region grant.

## Live inference costs money

    python -m isolated.launch bedrock-probe
    python -m isolated.audit_log

The probe makes one short request (32 output tokens maximum) with one SDK
attempt. Expect READY validation and a bedrock model event. If denied,
check propagation, the default project, region, account access, applicable
denies and guardrail permissions. On throttling stop before retrying.
A validation error may indicate an unsupported model, schema or parameter.
The launcher never falls back to the host user for inference.

    FINRESEARCH_PROVIDER=bedrock python -m isolated.launch review
    python -m isolated.audit_log

Use the unchanged APPROVED_KEY. Type NO for the refusal path. Only type
APPROVE security_test for an authorized paid run. Confirm a successful
research__read_approved_research event and a research://security_test citation
in the answer. A model may answer without using a tool. Record that as a
failed tool-selection test even if the process exits successfully.
The synthetic DemoTech question is available through:

    FINRESEARCH_PROVIDER=bedrock python -m isolated.launch demo

A fresh Bedrock graph permits up to four model calls with 512 output tokens
each. These caps do not bound input cost or aggregate monthly spend. For a
linear estimate pass --rates INPUT OUTPUT in USD per million to isolated.audit_log.
Guardrail fees and taxes are separate. Logs are private host files.

## Optional published guardrail

Set BEDROCK_GUARDRAIL_ID and BEDROCK_GUARDRAIL_VERSION together to a reviewed
local guardrail ID and positive published version in the same account and region.
Preview first. ApplyGuardrail is scoped to that ARN. If the policy already
exists without this permission, the helper refuses to replace it. Review the
diff and follow change control. No guardrail is created automatically.
This is client-side configuration, not mandatory IAM enforcement. Both absent
means no AWS guardrail. Filtered or interrupted output is rejected.
Unset both variables before selecting OpenAI.

## Rollback and evidence

Unset FINRESEARCH_PROVIDER, BEDROCK_GUARDRAIL_ID and BEDROCK_GUARDRAIL_VERSION
to return to the OpenAI default. Switching providers leaves IAM unchanged.
To revoke, first verify the host account and inspect the exact inline policy.
Only if it belongs to this exercise and is no longer needed, remove it with:

    aws iam delete-role-policy --profile ostrich --role-name finresearch-agent --policy-name FinResearchNovaMicroV1

Retain private evidence of commit, CI result, selected model/region,
probe trace, approval outcome, tool event, citation and token counts.
