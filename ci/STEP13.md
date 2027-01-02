# Security regression CI

Apply on top of Step 12. The Actions workflow runs on pushes to branches and
PR open, sync, reopen and ready events. Manual dispatch is available once
the workflow exists on the default branch. The stable job name is
"Agent security (Python 3.12)". Require the check in the repository ruleset
after the first successful run if merge enforcement is desired.

## Local run (Python 3.12, from the repository root)

    python -m venv /tmp/finresearch-ci
    /tmp/finresearch-ci/bin/python -m pip install -r ci/security-requirements.txt
    /tmp/finresearch-ci/bin/python -m pip check
    /tmp/finresearch-ci/bin/python ci/security.py

The dependency snapshot was resolved on Linux x86_64. Use the existing
finresearch Conda environment for local development on macOS if needed.
To update the snapshot, resolve boto3, pytest<10, mcp<2, langgraph<2,
langchain-openai<2 and jsonschema<5 in a clean Linux Python 3.12 venv.
Review the freeze and rerun CI. The application Dockerfile retains its
own dependency ranges.

## Container check

    python -m isolated.launch build
    docker run --rm -i --network=none --read-only --user=10001:10001 \\
      --cap-drop=ALL --security-opt=no-new-privileges --pids-limit=128 \\
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777 \\
      --entrypoint python finresearch-agent:local - < ci/smoke.py

The smoke harness replaces the S3 reader and listing client. It checks
the four MCP sessions, approval denial and signed-off synthetic fixture.
It does not test STS, deployed IAM or live S3. Run isolated.launch check
separately on the trusted Mac for live checks. Do not add credentials to CI.
Installation and build need network access. Only the smoke container has
network disabled. The pytest launcher drops inherited secrets and uses a
temporary home. This is not a sandbox for untrusted code.

The suite manifest sets minimum counts and rejects skips. When adding suites,
update ci/security.py. The policy contracts pin the Step 6 role design.
Review them with policy changes, including later Bedrock permissions.
A red check does not itself prevent merging without branch rules.
