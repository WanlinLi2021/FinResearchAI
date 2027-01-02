from unittest.mock import Mock
import pytest
from agents.aws_identity import verify_agent_identity

ACCOUNT = "123456789012"
ARN = f"arn:aws:sts::{ACCOUNT}:assumed-role/finresearch-agent/local"


def test_agent():
    sts = Mock()
    sts.get_caller_identity.return_value = dict(Account=ACCOUNT, Arn=ARN)
    assert verify_agent_identity(sts, ACCOUNT) == ARN


@pytest.mark.parametrize("arn,account", [
    (f"arn:aws:iam::{ACCOUNT}:user/ostrich", ACCOUNT),
    (ARN.replace("agent", "dev"), ACCOUNT),
    (ARN.replace("agent", "agent-extra"), ACCOUNT),
    (ARN.replace(ACCOUNT, "999999999999"), ACCOUNT),
    (ARN, "999999999999"),
    (ARN.removesuffix("local"), ACCOUNT),
    (None, ACCOUNT),
])
def test_wrong_identity(arn, account):
    sts = Mock()
    sts.get_caller_identity.return_value = dict(Account=account, Arn=arn)
    with pytest.raises(RuntimeError):
        verify_agent_identity(sts, ACCOUNT)


def test_missing_config():
    with pytest.raises(RuntimeError):
        verify_agent_identity(Mock(), "")


def test_no_fallback():
    sts = Mock()
    sts.get_caller_identity.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        verify_agent_identity(sts, ACCOUNT)
