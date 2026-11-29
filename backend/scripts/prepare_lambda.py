import shutil
from pathlib import Path

IGNORED_FILES = ("*.py[cod]", ".env*")
IGNORED_DIRECTORIES = (
    "__pycache__",
    ".cache",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".tox",
)


def prepare_source(source_dir: Path | None = None) -> Path:
    source_dir = (source_dir or Path(__file__).resolve().parents[1]).resolve()
    app_dir = source_dir / "app"
    requirements_file = source_dir / "requirements.txt"
    staging_dir = source_dir / ".sam-src"

    if not app_dir.is_dir():
        raise FileNotFoundError(f"Application source directory does not exist: {app_dir}")
    if not requirements_file.is_file():
        raise FileNotFoundError(f"Runtime requirements file does not exist: {requirements_file}")
    if staging_dir.is_symlink() or (staging_dir.exists() and not staging_dir.is_dir()):
        raise NotADirectoryError(f"SAM source path is not a directory: {staging_dir}")

    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir()
    shutil.copytree(
        app_dir,
        staging_dir / "app",
        ignore=shutil.ignore_patterns(*IGNORED_FILES, *IGNORED_DIRECTORIES),
    )
    shutil.copy2(requirements_file, staging_dir / "requirements.txt")
    return staging_dir


if __name__ == "__main__":
    print(prepare_source())
