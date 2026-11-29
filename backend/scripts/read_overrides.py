import json
import shlex
import sys
import tomllib
from pathlib import Path

SAFE_PARAMETERS = {
    "AppName",
    "AppEnvironment",
    "CorsOrigins",
    "StorageBackend",
    "StorageDir",
    "S3Bucket",
    "S3EndpointUrl",
    "S3Region",
    "S3PresignSeconds",
    "S3ForcePathStyle",
}


def read_overrides(config_path: Path) -> dict[str, str]:
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    raw = (
        config.get("default", {})
        .get("deploy", {})
        .get("parameters", {})
        .get("parameter_overrides", "")
    )
    overrides: dict[str, str] = {}
    for item in shlex.split(raw):
        key, value = item.split("=", 1)
        if key in SAFE_PARAMETERS:
            overrides[key] = value
    return overrides


if __name__ == "__main__":
    try:
        print(json.dumps(read_overrides(Path(sys.argv[1]))))
    except (OSError, ValueError, tomllib.TOMLDecodeError):
        print("Could not read safe parameter overrides from samconfig.toml.", file=sys.stderr)
        raise SystemExit(1) from None
