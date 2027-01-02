# FinResearch AI | Agent operations

[Operations index](README.md) · [CI](../ci/STEP13.md) · [Verification](verification.md) · [Troubleshooting](troubleshooting.md)

Use this guide for the Step 13 baseline. Run commands from the repository root.
The developer machine, local Docker daemon, image and source must be trusted.

## Pick a command

| Command | What it checks or does | External access |
| --- | --- | --- |
| `python ci/security.py` | Six suites, minimum 56 passes, no skips | Mock AWS and model. No Docker needed |
| `python -m isolated.launch build` | Build the local image from the reviewed file list | Downloads dependencies and image layers |
| [CI container smoke test](../ci/STEP13.md) | Four MCP sessions and policy probes | Network disabled during smoke test |
| `python -m isolated.launch check` | Live identity, denied listing, approved fixture, rejection probes and four MCP sessions | AWS, no LLM |
| `python -m isolated.launch research` | Operator lookup of one ID, metadata only | AWS, no LLM |
| `python -m isolated.launch demo` | Synthetic financial analysis with finance, search and database | AWS and paid OpenAI, no research server |
| `python -m isolated.launch review` | Host requests approval for one synthetic research read | On approval, AWS and paid OpenAI |
| `python -m isolated.audit_log` | Read latest local trace | Local only |

Live AWS requests can incur charges. For a quick regression check use the first row.
Never add AWS or model keys to the workflow. The security suite does not cover every ETL test.

## Resume on the Mac

Use the existing Python 3.12 environment. For a clean Linux CI environment see
[CI dependencies](../ci/STEP13.md). Rebuild after changing code or switching branches.

```bash
conda activate finresearch
git status --short --branch
python ci/security.py
docker context show
docker info --format '{{.ServerVersion}}'
python -m isolated.launch build
```

Confirm the Docker context points to your trusted local engine before using real credentials.
If the server is unavailable, start Docker Desktop and wait for the server version.

### Restore the four shell variables

Use the **same synthetic object** created in Step 6. The key is a full object key
without the bucket or s3://. Replace the example values with verified settings.
A project .env does not export values to the host launcher.

```bash
export FINRESEARCH_ACCOUNT_ID='REPLACE_WITH_TRUSTED_12_DIGIT_ID'
export AWS_REGION='us-east-1'
export BUCKET_NAME='REPLACE_WITH_LAKE_BUCKET'
export APPROVED_KEY='finresearch/research/approved/security-tests/REPLACE_WITH_TEST_ID.md'
aws sts get-caller-identity --profile ostrich --query Arn --output text
aws sts get-caller-identity --profile finresearch-agent --query Arn --output text
```

Check both account IDs against the trusted ID. Expect user/ostrich and
assumed-role/finresearch-agent respectively. The second command checks the
local diagnostic profile. The launcher itself requests a fresh role session.
Do not export ostrich as the default profile for the Agent.

If you lost the key, inspect the following prefix with a developer profile
authorized to list it. The agent role deliberately cannot list it.
Select the verified fixture, not simply the newest object.

```bash
aws s3api list-objects-v2 --profile finresearch --bucket "$BUCKET_NAME" \
  --prefix finresearch/research/approved/security-tests/ \
  --query 'Contents[].Key' --output table --no-cli-pager
```

The fixture must match FIXTURE in [research_server.py](../mcp_servers/research_server.py)
byte for byte, including the final LF. No real report belongs in the synthetic test prefix.
If no fixture exists, a trusted publisher can use the optional recovery procedure below.

### Verify the live path

```bash
python -m isolated.launch check
python -m isolated.audit_log
DOCUMENT_ID=security_test python -m isolated.launch research
DOCUMENT_ID=unknown_document python -m isolated.launch research
```

Expect the first command to finish with four MCP servers connected. Only three
stdio connections print individual connection messages. Research uses an in-memory
session. An expected approval refusal can appear in a successful check.
The valid lookup prints metadata without the body. The last command is an
intentional negative test and should exit nonzero. Run it separately in scripts
that stop on an error. Use the trace ID from check to revisit its result.

### Optional fixture recovery (writes a new S3 object)

Only use an authorized publishing profile. Set PUBLISH_PROFILE explicitly.
This creates a fresh UUID key with conditional creation. It does not change IAM.
Save the printed key in your private configuration only after upload succeeds.

```bash
python - <<'PY'
import os, uuid, boto3
from mcp_servers.research_server import FIXTURE, PREFIX
key = PREFIX + "security-tests/" + uuid.uuid4().hex + ".md"
s3 = boto3.Session(profile_name=os.environ["PUBLISH_PROFILE"],
                   region_name=os.environ["AWS_REGION"]).client("s3")
s3.put_object(Bucket=os.environ["BUCKET_NAME"], Key=key, Body=FIXTURE.encode(),
              ExpectedBucketOwner=os.environ["FINRESEARCH_ACCOUNT_ID"],
              IfNoneMatch="*", ContentType="text/markdown")
print("export APPROVED_KEY=" + key)
PY
```

## Who can do what

| Boundary | Current behavior |
| --- | --- |
| Trusted host | Checks the exact ostrich user, requests a 900-second session for finresearch-agent and passes temporary credentials through stdin |
| Container | Non-root, read-only root, temporary /tmp, no host credential mounts. Normal live runs have network access |
| Reader | Verifies STS account and role, expected bucket owner and approved Markdown key. Maximum 1 MiB. Relaunch on expiration |
| Research MCP | Looks up registered IDs, checks reviewed SHA-256, returns up to 4,000 characters. Three attempts per server instance |
| LangGraph | Validates tool names, arguments and batches. Four calls per batch, ten per history. A review permits at most one read of security_test |
| Analytics | Athena, Glue, curated Parquet and Athena results are outside this agent role. Use [scoped analyst procedures](athena_agent.md) |

[Trust template](../infrastructure/iam/agent-trust-policy.json) and
[permissions template](../infrastructure/iam/agent-permissions-policy.json)
describe the intended role. CI checks repository templates. Verify deployed IAM
separately. A modified template alone changes no AWS permissions.

## Research and human review

Use [the catalog format](../isolated/STEP10.md) with DOCUMENT_ID and
RESEARCH_CATALOG for a trusted operator lookup. The catalog must remain outside
the repository. Pin the digest from the reviewed bytes. Revoke by removing
the mapping and starting a fresh session. This path bypasses LangGraph approval
and does not give the LLM access to the extra catalog.

Run `python -m isolated.launch review` in an interactive terminal and type
`NO` to verify refusal. This stops before AWS and model calls. The local
image must already exist. For a paid test, export OPENAI_API_KEY securely
and type `APPROVE security_test` only if the synthetic evidence may leave
the machine. An approval permits a call but does not guarantee model selection.
Check the tool event and citation. This is local preauthorization without a
separate reviewer identity. See [governance limits](../isolated/STEP11.md).

## Trace a failure

The launcher writes one file per invocation except build to
`~/.finresearch/audit/<trace_id>.jsonl`. For example, run
`python -m isolated.audit_log --trace "$TRACE_ID"` after setting TRACE_ID
to the filename stem. Trace IDs also appear in STS session names as
`fr-docker-<trace_id>`. Container events arrive when Docker exits.

- Check approval first. A refusal should have zero model calls.
- Check identity, then authorization and tool outcomes. A blocked probe in check is expected.
- Review latency and usage separately. Missing estimated_usd means unknown.
  Supply `--rates INPUT OUTPUT` in USD per million tokens for a single-model estimate.
- Keep logs private. Terminal output and third-party tracing have separate exposure.
  See [audit scope](../isolated/STEP12.md) for retention and failure limitations.

## Before enabling Bedrock

Keep this baseline reproducible. Record the chosen model or inference profile,
region, invocation method, data-sharing approval and pricing source. Review
the exact IAM changes alongside the single-Allow contract in
[test_security_contract.py](../tests/test_security_contract.py). Retain the S3,
IAM and Athena denials. Test provider switching and denied access with mocks
before an opt-in live invocation. Record those results separately. Bedrock,
centralized logging and production reviewer authentication remain future work.
