"""Phase 0 setup verification tests."""

import importlib
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_project_structure():
    assert (ROOT / "src").is_dir()
    assert (ROOT / "tests").is_dir()
    assert (ROOT / "docs").is_dir()
    assert (ROOT / "dataset" / "movie_buddy_starter_3000.xlsx").is_file()
    assert (ROOT / "requirements.txt").is_file()
    assert (ROOT / ".gitignore").is_file()
    assert (ROOT / ".env.example").is_file()


def test_gitignore_hides_env():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore
    assert ".venv/" in gitignore


def test_core_packages_import_without_torch():
    for pkg in ("openpyxl", "pandas", "fastembed", "chromadb", "groq", "dotenv", "streamlit"):
        importlib.import_module(pkg)

    # Confirm PyTorch and sentence-transformers are NOT installed
    for forbidden in ("torch", "sentence_transformers"):
        try:
            importlib.import_module(forbidden)
            raise AssertionError(f"{forbidden} must not be installed (free-tier 512 MB RAM limit)")
        except ImportError:
            pass
