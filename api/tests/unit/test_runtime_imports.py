"""The image installs the runtime dependencies only: application code must not import a
development package (type stubs, test doubles) outside an `if TYPE_CHECKING:` block."""

import ast
import tomllib
from pathlib import Path

API = Path(__file__).resolve().parents[2]
SOURCE = API / "src" / "docchat"


def dev_only_modules() -> set[str]:
    project = tomllib.loads((API / "pyproject.toml").read_text())
    names = {
        requirement.split("[")[0].split(">")[0].split("=")[0].strip()
        for requirement in project["dependency-groups"]["dev"]
    }
    modules = {name.replace("-", "_") for name in names}
    # Stub packages install modules under other names.
    modules |= {"mypy_boto3_s3", "celery_stubs", "docker"}
    return modules - {"httpx"}  # also a runtime dependency (through the SDKs)


def runtime_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    guarded = {
        id(node)
        for block in ast.walk(tree)
        if isinstance(block, ast.If) and "TYPE_CHECKING" in ast.unparse(block.test)
        for node in ast.walk(block)
    }
    found = set()
    for node in ast.walk(tree):
        if id(node) in guarded:
            continue
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def test_application_code_imports_no_development_package() -> None:
    forbidden = dev_only_modules()
    offenders = {
        str(path.relative_to(SOURCE)): sorted(runtime_imports(path) & forbidden)
        for path in SOURCE.rglob("*.py")
        if runtime_imports(path) & forbidden
    }

    assert offenders == {}, f"move these imports under `if TYPE_CHECKING:`: {offenders}"
