"""Test that all third-party imports in first-party modules are declared in pyproject.toml.

This test parses pyproject.toml for declared dependencies and scans atlas/**/*.py
for top-level third-party imports, asserting every such import maps to a
declared dependency.
"""

from __future__ import annotations

import ast
import sys
import tomllib
from pathlib import Path

# Mapping from import module name to distribution name (PyPI package name)
# Only includes mappings where the import name differs from the distribution name.
IMPORT_TO_DIST: dict[str, str] = {
    "yaml": "pyyaml",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "Crypto": "pycryptodome",
    "cv2": "opencv-python",
    "PIL": "pillow",
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "jwt": "pyjwt",
    "openssl": "pyopenssl",
    "ldap": "python-ldap",
    "mysql": "mysqlclient",
    "psycopg2": "psycopg2-binary",
    "pymongo": "pymongo",
    "sqlalchemy": "sqlalchemy",
    "alembic": "alembic",
    "celery": "celery",
    "flask": "flask",
    "django": "django",
    "fastapi": "fastapi",
    "starlette": "starlette",
    "uvicorn": "uvicorn",
    "gunicorn": "gunicorn",
    "pytest": "pytest",
    "hypothesis": "hypothesis",
    "mypy": "mypy",
    "ruff": "ruff",
    "black": "black",
    "isort": "isort",
    "pre_commit": "pre-commit",
    "tomli": "tomli",
    "packaging": "packaging",
    "setuptools": "setuptools",
    "wheel": "wheel",
    "pip": "pip",
    "virtualenv": "virtualenv",
    "tox": "tox",
    "nox": "nox",
    "coverage": "coverage",
    "pytest_cov": "pytest-cov",
    "pytest_mock": "pytest-mock",
    "pytest_asyncio": "pytest-asyncio",
    "freezegun": "freezegun",
    "faker": "faker",
    "factory_boy": "factory-boy",
    "responses": "responses",
    "vcrpy": "vcrpy",
    "requests_mock": "requests-mock",
    "httpx": "httpx",
    "aiohttp": "aiohttp",
    "websockets": "websockets",
    "numpy": "numpy",
    "pandas": "pandas",
    "scipy": "scipy",
    "matplotlib": "matplotlib",
    "seaborn": "seaborn",
    "plotly": "plotly",
    "bokeh": "bokeh",
    "altair": "altair",
    "yfinance": "yfinance",
    "fyers_apiv3": "fyers-apiv3",
    "vollib": "vollib",
    "py_vollib_vectorized": "py_vollib_vectorized",
    "duckdb": "duckdb",
    "pytz": "pytz",
    "python_dateutil": "python-dateutil",
    "lxml": "lxml",
    "requests": "requests",
}


def get_declared_dependencies() -> set[str]:
    """Parse pyproject.toml and return set of declared dependency names (normalized)."""
    pyproject_path = Path(__file__).parent.parent / "pyproject.toml"
    with open(pyproject_path, "rb") as f:
        data = tomllib.load(f)

    deps = data.get("project", {}).get("dependencies", [])
    declared = set()
    for dep in deps:
        name = (
            dep.split("[")[0]
            .split(">")[0]
            .split("<")[0]
            .split("=")[0]
            .split("~")[0]
            .split("!")[0]
            .strip()
        )
        declared.add(name.lower().replace("-", "_"))
    return declared


def scan_first_party_imports() -> set[str]:
    """Scan atlas/**/*.py for top-level third-party imports."""
    atlas_root = Path(__file__).parent.parent / "atlas"
    imports: set[str] = set()

    for py_file in atlas_root.rglob("*.py"):
        with open(py_file, encoding="utf-8") as f:
            try:
                tree = ast.parse(f.read(), filename=str(py_file))
            except SyntaxError:
                continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_level = alias.name.split(".")[0]
                    imports.add(top_level)
            elif isinstance(node, ast.ImportFrom):
                if node.module and node.level == 0:  # Absolute import
                    top_level = node.module.split(".")[0]
                    imports.add(top_level)

    return imports


def test_dependency_declarations() -> None:
    """Test that all third-party imports in atlas/ are declared in pyproject.toml."""
    declared = get_declared_dependencies()
    imports = scan_first_party_imports()

    # Filter to third-party imports only (not stdlib, not local)
    stdlib_modules = sys.stdlib_module_names if hasattr(sys, "stdlib_module_names") else frozenset()
    third_party_imports = {
        imp for imp in imports if imp not in stdlib_modules and not imp.startswith("atlas")
    }

    # Map imports to distribution names
    missing = []
    for imp in sorted(third_party_imports):
        dist_name = IMPORT_TO_DIST.get(imp, imp).lower().replace("-", "_")
        if dist_name not in declared:
            missing.append(f"{imp} -> {dist_name}")

    if missing:
        raise AssertionError(
            "The following third-party imports are not declared in pyproject.toml:\n"
            + "\n".join(f"  - {m}" for m in missing)
            + "\n\nAdd them to [project] dependencies in pyproject.toml."
        )


def test_scipy_websockets_versions() -> None:
    """Test that scipy and websockets have compatible version constraints."""
    pyproject_path = Path(__file__).parent.parent / "pyproject.toml"
    with open(pyproject_path, "rb") as f:
        data = tomllib.load(f)

    deps = data.get("project", {}).get("dependencies", [])
    dep_dict = {}
    for dep in deps:
        name = (
            dep.split("[")[0]
            .split(">")[0]
            .split("<")[0]
            .split("=")[0]
            .split("~")[0]
            .split("!")[0]
            .strip()
        )
        dep_dict[name.lower()] = dep

    # Check scipy version allows Python 3.11
    scipy_dep = dep_dict.get("scipy", "")
    assert "1.17" in scipy_dep or "1.16" in scipy_dep or "1.15" in scipy_dep, (
        f"scipy dependency '{scipy_dep}' may not support Python 3.11. "
        "Use scipy>=1.17.0 (last 3.11-compatible line)."
    )

    # Check websockets version is legacy-compatible (<14)
    ws_dep = dep_dict.get("websockets", "")
    assert "<14" in ws_dep or "<=13" in ws_dep, (
        f"websockets dependency '{ws_dep}' must be <14 for legacy API compatibility. "
        "Use websockets>=12.0,<14."
    )

    # Check aiohttp is declared
    assert "aiohttp" in dep_dict, "aiohttp must be declared in dependencies"


if __name__ == "__main__":
    test_dependency_declarations()
    test_scipy_websockets_versions()
    print("All dependency declaration tests passed!")
