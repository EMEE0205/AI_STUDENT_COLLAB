import pytest

from tests.agent.fakes import FakeLLM
from tests.test_api import ARJUN  # noqa: F401  (shared ids)


def unavailable_llm():
    return FakeLLM([], available=False)


@pytest.fixture
def agent_client(client):
    """The normal API client, with a fresh agent runtime and no model unless a test plugs one in."""
    client.app.state.agent_runtime = None
    client.app.state.agent_llm = unavailable_llm()
    yield client
    client.app.state.agent_runtime = None
    client.app.state.agent_llm = None


def use_llm(client, llm):
    client.app.state.agent_runtime = None
    client.app.state.agent_llm = llm if llm is not None else unavailable_llm()
    return llm
