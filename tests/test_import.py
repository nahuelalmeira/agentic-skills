import importlib


def test_package_import() -> None:
    module = importlib.import_module("agentic_skills")
    assert hasattr(module, "__version__")
