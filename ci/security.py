"""Run from a checkout. No interactive launch, paid requests or live AWS tests."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SUITES = {"agent_identity": 10, "isolated_runtime": 11, "research_mcp": 7,
          "governance": 16, "audit": 6, "security_contract": 6, "bedrock": 21}


def main():
    paths = [f"tests/test_{s}.py" for s in SUITES]
    for path in paths + ["agents/audit.py", "isolated/audit_log.py"]:
        if not (ROOT / path).is_file():
            raise SystemExit(f"Missing {path}. Include Steps 7-12 before running CI.")
    with tempfile.TemporaryDirectory() as tmp:
        env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TMPDIR") if k in os.environ}
        env.update(HOME=tmp, AWS_EC2_METADATA_DISABLED="true", AWS_CONFIG_FILE=os.devnull,
                   AWS_SHARED_CREDENTIALS_FILE=os.devnull, RUN_AGENT_AWS_TESTS="0",
                   LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONDONTWRITEBYTECODE="1")
        report = Path(tmp) / "junit.xml"
        process = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short",
                                  "-p", "no:cacheprovider", "--junitxml", str(report), *paths],
                                 cwd=ROOT, env=env)
        if process.returncode:
            raise SystemExit(process.returncode)
        cases = ET.parse(report).findall(".//testcase")
        lines = ["## Agent security regression", "", "| Suite | Passed |", "|---|---:|"]
        for suite, minimum in SUITES.items():
            passed = sum(c.get("classname", "").split(".")[-1] == "test_" + suite
                         and c.find("skipped") is None for c in cases)
            lines.append(f"| {suite} | {passed} |")
            if passed < minimum:
                raise SystemExit(f"Missing tests in {suite}: {passed} < {minimum}")
        if any(c.find("skipped") is not None for c in cases):
            raise SystemExit("Skipped security checks")
        print("\n".join(lines))
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                print("\n".join(lines), file=f)


if __name__ == "__main__":
    main()
