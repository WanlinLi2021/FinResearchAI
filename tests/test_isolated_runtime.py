import io
from unittest.mock import Mock, patch
import tarfile

import pytest

from agents.research_store import make_reader, PREFIX, LIMIT
from isolated import launch

ACCOUNT = "123456789012"


def reader(token="temporary", role="finresearch-agent"):
    session = Mock(region_name="us-east-1")
    session.get_credentials.return_value.get_frozen_credentials.return_value = Mock(
        token=token, access_key="test", secret_key="test")
    with patch("agents.research_store.boto3.Session") as factory:
        sts, s3 = Mock(), Mock()
        sts.get_caller_identity.return_value = dict(
            Account=ACCOUNT, Arn=f"arn:aws:sts::{ACCOUNT}:assumed-role/{role}/sample")
        factory.return_value.client.side_effect = [sts, s3]
        return make_reader(session, ACCOUNT, "sample-bucket"), s3


def test_read():
    read, s3 = reader()
    s3.get_object.return_value = {"Body": io.BytesIO(b"ok")}
    assert read(PREFIX+"a.md") == "ok"
    s3.get_object.assert_called_once_with(Bucket="sample-bucket", Key=PREFIX+"a.md",
                                          ExpectedBucketOwner=ACCOUNT)


@pytest.mark.parametrize("key", ["raw/a.md", PREFIX+"../a.md", PREFIX+"a.csv",
                                 PREFIX+"a//b.md", PREFIX+"%2e%2e/x.md"])
def test_invalid(key):
    read, s3 = reader()
    with pytest.raises(ValueError):
        read(key)
    s3.get_object.assert_not_called()


def test_limit():
    read, s3 = reader()
    s3.get_object.return_value = {"Body": io.BytesIO(b"x"*(LIMIT+1))}
    with pytest.raises(ValueError):
        read(PREFIX+"a.md")


def test_no_static():
    with pytest.raises(RuntimeError):
        reader(token=None)


def test_no_dev():
    with pytest.raises(RuntimeError):
        reader(role="finresearch-dev")


def test_context():
    with tarfile.open(fileobj=io.BytesIO(launch.context())) as tar:
        assert set(tar.getnames()) == set(launch.FILES)
        assert all(n.endswith(".py") or n == "isolated/Dockerfile" for n in tar.getnames())


def test_launch(monkeypatch, tmp_path):
    import isolated.audit_log as log
    monkeypatch.setattr(log, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["launch", "check"])
    with patch.object(launch, "payload", return_value=b"dummy-token"),          patch("subprocess.check_output", return_value="sha256:local"),          patch("subprocess.run") as run:
        run.return_value.stdout = b'FR_AUDIT_V1 {"event":"runtime","status":"ok"}\n'
        launch.main()
        args = run.call_args.args[0]
        assert "--read-only" in args and "--cap-drop=ALL" in args
        assert not set(args).intersection({"-v", "--mount", "-e", "--env-file", "dummy-token"})
        assert run.call_args.kwargs["input"] == b"dummy-token"
