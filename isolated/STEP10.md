# Approved research MCP

Build and run from the project root using the Step 9 environment (including
APPROVED_KEY, the unchanged synthetic Step 6 Markdown file with LF endings).

    python -m isolated.launch build
    python -m isolated.launch check
    DOCUMENT_ID=security_test python -m isolated.launch research

Research mode prints metadata only. To add reviewed Markdown, set RESEARCH_CATALOG
to a trusted local JSON file outside the repo with this shape:

    {"AAPL_2026":{"key":"finresearch/research/approved/reports/AAPL.md","sha256":"<64 lowercase hex characters>"}}

Pin the digest of the reviewed UTF-8 bytes, including line endings. Set
DOCUMENT_ID=AAPL_2026 for that run. Only research mode loads extra entries.
The host controls approval. Remove a revoked entry and restart. No live
revocation or signature verification of the local manifest is implemented.
The three-call budget belongs to the in-memory server instance, not a global quota.
No extra AWS role, network listener or credentials for stdio subprocesses.
Keep the existing IAM restrictions. The catalog is an application control,
not an IAM boundary. Never treat retrieved text as instructions.
Demo can use the synthetic fixture if APPROVED_KEY is set. It invokes an
external model. Its default question does not guarantee a research call.
