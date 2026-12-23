import ast
from pathlib import Path

CODE = sorted(Path("src").glob("*.py"))
FORBIDDEN_GEN_LIBS = {"openai", "anthropic", "langchain", "llama_index", "transformers", "litellm"}
NETWORK_ROOTS = {"httpx", "requests", "urllib", "aiohttp"}
ALLOWED_NETWORK_FILES = {"embed_client.py", "embed_router.py", "api.py"}

def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods

def test_no_generative_llm_libraries():
    bad = [(p.name, m) for p in CODE for m in _imports(p) if m.split(".")[0] in FORBIDDEN_GEN_LIBS]
    assert not bad, f"Generative LLM library imported (verbatim-only policy): {bad}"

def test_no_generate_content_calls():
    bad = [p.name for p in CODE if "generate_content(" in p.read_text(encoding="utf-8")]
    assert not bad, f"Generative synthesis call detected: {bad}"

def test_network_isolated_to_transport_layer():
    bad = [
        (p.name, m)
        for p in CODE
        if p.name not in ALLOWED_NETWORK_FILES
        for m in _imports(p)
        if m.split(".")[0] in NETWORK_ROOTS
    ]
    assert not bad, f"Network library imported outside transport layer: {bad}"
