"""Create a Windows ZIP, optionally including a freshly reconstructed public index."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from cutatlas.config import ROOT, Paths
from tools.starter import starter

ROOT_FILES = (
    "CutAtlas.cmd",
    "setup.ps1",
    "README.md",
    "THIRD_PARTY_NOTICES.md",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    ".gitignore",
    "games.yaml",
    "cutatlas/schema.sql",
    "classifier/characters.json",
    "web/package.json",
    "web/package-lock.json",
    "web/index.html",
    "web/tsconfig.json",
    "web/vite.config.ts",
    "web/playwright.config.ts",
    "docs/configuration.md",
    "docs/verification.md",
)
INCLUDES = (
    "cutatlas/*.py",
    "classifier/*.py",
    "archiver/*.py",
    "collector/*.py",
    "tools/*.py",
    "tests/test_*.py",
    "tests/conftest.py",
    "web/*.py",
    "web/src/*.tsx",
    "web/src/*.ts",
    "web/src/*.css",
    "web/e2e/*.spec.ts",
    "web/public/*.svg",
    "web/dist/index.html",
    "web/dist/*.svg",
    "web/dist/assets/*.js",
    "web/dist/assets/*.css",
    "web/dist/assets/*.woff2",
)


def build(root: Path = ROOT, *, indexed: Paths | None = None):
    target = root / "release"
    target.mkdir(exist_ok=True)
    package = target / ("CutAtlas-windows-indexed.zip" if indexed else "CutAtlas-windows.zip")
    base = "CutAtlas-Indexed/" if indexed else "CutAtlas/"
    allowed_data = (
        {base + "data/" + name for name in ("catalog.json", "archive.db")} if indexed else set()
    )
    inputs = {root / name for name in ROOT_FILES}
    for pattern in INCLUDES:
        inputs.update(root.glob(pattern))
    if root / "web/dist/index.html" not in inputs:
        raise FileNotFoundError("Build the frontend first.")
    with NamedTemporaryFile(dir=target, suffix=".tmp", delete=False) as temp:
        tmp = Path(temp.name)
    try:
        with ZipFile(tmp, "w", compression=ZIP_DEFLATED, compresslevel=8) as archive:
            for file in sorted(inputs):
                if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):
                    raise ValueError(f"Invalid package input: {file.name}")
                archive.write(file, base + file.relative_to(root).as_posix())
            archive.writestr(base + "overrides.json", json.dumps({"rules": []}, indent=2) + "\n")
            if indexed:
                with TemporaryDirectory(prefix="cutatlas-index-") as work:
                    clean = starter(indexed, Path(work), root / "games.yaml")
                    for name in sorted(allowed_data):
                        archive.write(clean.home / Path(name).name, name)
        with ZipFile(tmp) as archive:
            if error := archive.testzip():
                raise ValueError(f"CRC mismatch: {error}")
            names = archive.namelist()
            for item in names:
                if item not in allowed_data and set(Path(item).parts) & {
                    "data",
                    ".local",
                    ".lazyweb",
                    ".venv",
                    "node_modules",
                    "__pycache__",
                }:
                    raise ValueError(f"Unexpected file: {item}")
            if not allowed_data.issubset(names):
                raise ValueError("시작용 색인 파일이 누락되었습니다.")
        os.replace(tmp, package)
    finally:
        tmp.unlink(missing_ok=True)
    sha = hashlib.sha256(package.read_bytes()).hexdigest()
    package.with_suffix(".zip.sha256").write_text(f"{sha}  {package.name}\n", encoding="ascii")
    print(f"{package.name} | {len(names)} files | {package.stat().st_size:,} bytes | SHA-256 {sha}")
    return package


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--indexed", action="store_true", help="공개 관측 기록만으로 시작용 색인 재구성")
    parser.add_argument("--home", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    build(indexed=Paths(home=args.home.resolve()) if args.indexed else None)
