from unittest.mock import Mock

import langfuse
import pytest

from bloodhound_f14.classify import Classifier


@pytest.fixture
def observer(monkeypatch):
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://localhost:3000")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    factory = Mock()
    monkeypatch.setattr(langfuse, "get_client", factory)
    return factory


def test_metadata_only(observer):
    client = Mock()
    client.chat.return_value.message.content = '{"topics":["private response"]}'
    assert Classifier(client, "local").topics("private input") == ["private response"]
    start = observer.return_value.start_observation
    start.assert_called_once_with(name="classify_topics", model="local", as_type="generation")
    start.return_value.update.assert_not_called()
    start.return_value.end.assert_called_once_with()


def test_error_status_preserves_original_error(observer):
    client = Mock()
    client.chat.side_effect = ValueError("private error")
    span = observer.return_value.start_observation.return_value
    span.end.side_effect = RuntimeError("telemetry unavailable")
    with pytest.raises(ValueError, match="private error"):
        Classifier(client).topics("private input")
    span.update.assert_called_once_with(level="ERROR")
    span.end.assert_called_once_with()


@pytest.mark.parametrize(
    "missing", ["LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"]
)
def test_partial_config_is_off(observer, monkeypatch, missing):
    monkeypatch.delenv(missing)
    client = Mock()
    client.chat.return_value.message.content = '{"topics":[]}'
    assert Classifier(client).topics("private input") == []
    observer.assert_not_called()
