"""Guards the dependency rule: the domain imports only the standard library and itself."""

import ast
import sys
from pathlib import Path

DOMAIN_DIR = Path(__file__).resolve().parents[2] / "domain"
DOMAIN_PACKAGE = "apps.trips.domain"


def imported_modules(source_file: Path) -> set[str]:
    tree = ast.parse(source_file.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                modules.add(node.module)
            elif node.level > 1:
                # "from ..services import x" climbs out of the flat domain package.
                modules.add("." * node.level + (node.module or ""))
    return modules


def is_allowed(module: str) -> bool:
    top_level = module.split(".")[0]
    return top_level in sys.stdlib_module_names or module.startswith(DOMAIN_PACKAGE)


def test_domain_imports_only_stdlib_and_itself() -> None:
    source_files = sorted(DOMAIN_DIR.glob("*.py"))
    assert source_files, "domain package not found"

    violations = [
        f"{source_file.name} imports {module}"
        for source_file in source_files
        for module in sorted(imported_modules(source_file))
        if not is_allowed(module)
    ]
    assert violations == []
