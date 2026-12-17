"""Guard test: fails if the repo could be making a model call other than Param 2 Embedding.
Run before every commit:  pytest -q
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = [p for d in ("src", "app") for p in (ROOT / d).rglob("*.py")]
CODE.append(ROOT / "config.py")

FORBIDDEN_ROOTS = {
    "torch", "tensorflow", "transformers", "sentence_transformers", "openai", "anthropic", "cohere", "litellm",
    "langchain", "llama_index", "llama_cpp", "vertexai", "google.generativeai", "google.genai", "mistralai",
    "groq", "together", "ollama", "rank_bm25", "flair", "fasttext", "gensim", "spacy", "faiss", "onnxruntime",
    "googletrans", "deep_translator", "translate", "sentencepiece", "tokenizers", "huggingface_hub",
}
NETWORK_ROOTS = {"requests", "httpx", "aiohttp", "urllib3", "http", "socket", "urllib"}


def _imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_no_forbidden_model_libraries():
    bad = [(p.name, m) for p in CODE for m in _imports(p)
           if m.split(".")[0] in FORBIDDEN_ROOTS or m in FORBIDDEN_ROOTS]
    assert not bad, f"Forbidden model library imported: {bad}"


def test_only_embed_client_touches_network():
    bad = [(p.name, m) for p in CODE if p.name != "embed_client.py" for m in _imports(p)
           if m.split(".")[0] in NETWORK_ROOTS]
    assert not bad, f"Network library imported outside embed_client.py: {bad}"


def test_keyword_baseline_only_in_eval():
    bad = [p.name for p in CODE if p.name != "eval.py"
           and any(m.startswith("sklearn.feature_extraction") for m in _imports(p))]
    assert not bad, f"TF-IDF/keyword search must stay in eval.py only: {bad}"
