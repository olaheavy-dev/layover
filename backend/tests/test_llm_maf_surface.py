"""Where MAF may be imported (#35): only app/llm/maf, and only there may a MAF client be built.
The import contract (lint-imports) says the first; this reads the syntax tree for both, so a client
built under another name or a lazy import is caught too."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).parents[1] / "src" / "app"
MAF = SRC / "llm" / "maf"
CLIENTS = {
    "OpenAIChatClient",
    "OpenAIChatCompletionClient",
    "RawOpenAIChatClient",
    "AnthropicClient",
    "RawAnthropicClient",
    "BaseChatClient",
}

# The scripted model (CHAT_REPLIES=scripted) subclasses the base chat client and builds no provider
# client; scripted.install puts it on the gateway behind the same check_chain. Nothing else here.
ALLOWED_IN: dict[str, frozenset[str]] = {"scripted.py": frozenset({"BaseChatClient"})}


def client_lines(source: str, allowed: frozenset[str]) -> list[int]:
    """The lines of `source` that name a MAF client other than the `allowed` ones, including a client
    imported under another name (`import AnthropicClient as A`, then `A(...)`) (#223)."""
    forbidden = CLIENTS - allowed
    tree = ast.parse(source)
    # Each renamed import of a forbidden client: the new name counts as the client, and the import
    # line itself is flagged, since a rename is the only reason to look at an import here.
    aliases: dict[str, str] = {}
    lines: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.asname and alias.name in forbidden:
                    aliases[alias.asname] = alias.name
                    lines.append(node.lineno)
    for node in ast.walk(tree):
        name = node.id if isinstance(node, ast.Name) else getattr(node, "attr", None)
        if name in forbidden or name in aliases:
            lines.append(node.lineno)  # type: ignore[attr-defined]
    return sorted(lines)


def imported(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names += [f"{node.module}.{alias.name}" for alias in node.names]
    return names


def test_agent_framework_is_imported_only_under_app_llm_maf() -> None:
    offenders = [
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if MAF not in path.parents
        and any(name.split(".")[0].startswith("agent_framework") for name in imported(path))
    ]
    assert offenders == []


def test_a_maf_client_is_built_only_by_the_gateway() -> None:
    offenders: list[str] = []
    for path in MAF.glob("*.py"):
        if path.name == "gateway.py":
            continue
        allowed = ALLOWED_IN.get(path.name, frozenset())
        offenders += [f"{path.name}:{line}" for line in client_lines(path.read_text(), allowed)]
    assert offenders == []


def test_only_scripted_py_has_an_allowance() -> None:
    """The scripted model may name the base chat client and nothing else; no other file may."""
    assert {"scripted.py": frozenset({"BaseChatClient"})} == ALLOWED_IN


def test_the_checker_flags_a_provider_client_in_scripted_py() -> None:
    allowed = ALLOWED_IN["scripted.py"]
    assert client_lines("class A(BaseChatClient[Any]): ...", allowed) == []
    assert client_lines("x = AnthropicClient(model='m')", allowed) == [1]
    assert client_lines("from agent_framework.openai import OpenAIChatClient", allowed) == []
    assert client_lines("y = module.OpenAIChatClient()", allowed) == [1]


def test_the_checker_follows_a_renamed_client_import() -> None:
    """A client imported under another name is still a client (#223)."""
    allowed = ALLOWED_IN["scripted.py"]
    source = "from agent_framework.anthropic import AnthropicClient as A\nclient = A(model='m')\n"
    assert client_lines(source, allowed) == [1, 2]
    renamed_base = "from agent_framework import BaseChatClient as Base\nclass S(Base): ...\n"
    assert client_lines(renamed_base, allowed) == []
    assert client_lines(renamed_base, frozenset()) == [1, 2]


def test_the_maf_adapter_imports_no_langchain() -> None:
    for path in MAF.glob("*.py"):
        assert not [n for n in imported(path) if n.split(".")[0].startswith("lang")], path.name


def test_the_core_imports_no_maf_adapter() -> None:
    for path in (SRC / "llm" / "core").glob("*.py"):
        assert not [n for n in imported(path) if n.startswith("app.llm.maf")], path.name
