"""CTR-06: offline embeddings variable after the Jarvis -> Echo rename.

``ECHO_EMBEDDINGS_OFFLINE`` is the variable. When it is absent or empty, the former
``JARVIS_EMBEDDINGS_OFFLINE`` is read instead. Any non-empty value of the Echo
variable wins, even one that means « online ».
The names are written out here on purpose: the test must not follow the constant.
"""

from pathlib import Path

import pytest
from tools.rag import embeddings_offline

ECHO_ENV = "ECHO_EMBEDDINGS_OFFLINE"
LEGACY_ENV = "JARVIS_EMBEDDINGS_OFFLINE"
REPO = Path(__file__).resolve().parents[1]


def set_env(monkeypatch, echo: str | None, legacy: str | None) -> None:
    """``None`` = variable not defined at all."""
    for name, value in ((ECHO_ENV, echo), (LEGACY_ENV, legacy)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


@pytest.mark.unit
@pytest.mark.parametrize(("echo", "legacy", "offline"), [
    ("1", None, True),        # 6. the Echo variable alone
    (None, "1", True),        # 7. Echo absent: the former variable is read
    (None, None, False),      # 8. neither: online
    ("0", "1", False),        # 9. a non-empty Echo value wins, even « online »
    ("", "1", True),          # 10. an empty Echo value counts as absent
    ("1", "0", True),         # the Echo variable wins the other way too
    ("", "", False),          # both empty: online
    ("", None, False),        # Echo empty, former absent: online
], ids=["echo-only", "legacy-fallback", "none", "echo-0-wins", "echo-empty-falls-back",
        "echo-1-wins", "both-empty", "echo-empty-alone"])
def test_echo_variable_with_fallback_on_the_former_one(monkeypatch, echo, legacy, offline):
    set_env(monkeypatch, echo, legacy)
    assert embeddings_offline() is offline


@pytest.mark.unit
def test_env_example_documents_the_echo_variable_only():
    lines = (REPO / ".env.example").read_text(encoding="utf-8").splitlines()
    assert f"{ECHO_ENV}=" in lines                                # empty value = online
    assert not any(line.startswith(f"{LEGACY_ENV}=") for line in lines)   # no active former line
