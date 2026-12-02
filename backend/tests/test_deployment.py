from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.responses import RedirectResponse

from app.core.config import Settings
from app.services import storage
from scripts.prepare_lambda import prepare_source
from scripts.read_overrides import read_overrides


def test_sam_source_staging_contains_only_runtime_inputs(tmp_path):
    app_dir = tmp_path / "app"
    (app_dir / "api").mkdir(parents=True)
    (app_dir / "api" / "main.py").write_text("app = True\n")
    (app_dir / ".env.production").write_text("secret")
    (app_dir / ".pytest_cache").mkdir()
    (app_dir / "__pycache__").mkdir()
    (tmp_path / "requirements.txt").write_text("fastapi==0.115.*\n")
    for folder in ("data", "storage", "tests"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "excluded.txt").write_text("excluded")
    (tmp_path / ".env").write_text("secret")

    staged = prepare_source(tmp_path)
    (staged / "storage").mkdir()
    (staged / "storage" / "stale.txt").write_text("stale")

    staged = prepare_source(tmp_path)

    assert {path.name for path in staged.iterdir()} == {"app", "requirements.txt"}
    assert (staged / "app" / "api" / "main.py").is_file()
    assert not (staged / "app" / ".env.production").exists()
    assert not (staged / "app" / ".pytest_cache").exists()
    assert not (staged / "app" / "__pycache__").exists()
    assert not (staged / "storage").exists()


def test_sam_template_uses_standard_python_builder():
    template = (Path(__file__).resolve().parents[1] / "template.yaml").read_text()

    assert "CodeUri: .sam-src" in template
    assert "Runtime: python3.12" in template
    assert "BuildMethod:" not in template
    assert "SecretKey:" not in template
    assert "SECRET_KEY:" not in template


def test_lambda_runtime_dependencies_are_declared():
    requirements = (
        Path(__file__).resolve().parents[1] / "requirements.txt"
    ).read_text().lower()

    for package in (
        "fastapi",
        "sqlalchemy",
        "pydantic",
        "pydantic-settings",
        "psycopg",
        "boto3",
        "botocore",
        "mangum",
    ):
        assert any(
            line.split("[", maxsplit=1)[0].split("=", maxsplit=1)[0] == package
            for line in requirements.splitlines()
        ), f"{package} is missing from requirements.txt"


def test_sam_config_reader_returns_only_nonsecret_parameters(tmp_path):
    config = tmp_path / "samconfig.toml"
    config.write_text(
        '[default.deploy.parameters]\n'
        'parameter_overrides = "AppName=\\"NotesNest API\\" '
        'DatabaseUrl=\\"never-return-this\\" '
        'S3AccessKeyId=\\"also-secret\\" '
        'CorsOrigins=\\"https://example.com,https://preview.example.com\\""\n'
    )

    assert read_overrides(config) == {
        "AppName": "NotesNest API",
        "CorsOrigins": "https://example.com,https://preview.example.com",
    }


def test_postgres_url_normalization():
    assert (
        Settings(database_url="postgres://user:pass@db.example/app").database_url
        == "postgresql+psycopg://user:pass@db.example/app"
    )
    assert (
        Settings(database_url="postgresql://user:pass@db.example/app").database_url
        == "postgresql+psycopg://user:pass@db.example/app"
    )


def test_s3_settings_require_credentials():
    with pytest.raises(ValueError, match="S3_BUCKET"):
        Settings(storage_backend="s3")


def test_s3_file_response_sets_disposition(monkeypatch):
    calls: list[dict[str, object]] = []
    settings = SimpleNamespace(
        storage_backend="s3",
        s3_bucket="notes",
        s3_presign_seconds=300,
    )

    class FakeClient:
        def generate_presigned_url(self, operation, *, Params, ExpiresIn):
            calls.append({"operation": operation, "params": Params, "expires": ExpiresIn})
            return "https://r2.example/signed"

    monkeypatch.setattr(storage, "get_settings", lambda: settings)
    monkeypatch.setattr(storage, "get_s3_client", lambda: FakeClient())

    response = storage.get_file_response("TEST101/pyq/CAT1-2024.pdf")
    assert isinstance(response, RedirectResponse)
    assert response.status_code == 307
    assert response.headers["cache-control"] == "no-store"
    assert calls[0]["params"]["Key"] == "TEST101/pyq/CAT1-2024.pdf"
    assert calls[0]["params"]["ResponseContentDisposition"] == (
        'inline; filename="CAT1-2024.pdf"'
    )

    storage.get_file_response("TEST101/pyq/CAT1-2024.pdf", download=True)
    assert calls[1]["params"]["ResponseContentDisposition"] == (
        'attachment; filename="CAT1-2024.pdf"'
    )


def test_s3_sync_files_uploads_and_removes(tmp_path, monkeypatch, session_factory):
    from app.manage import sync_files
    from app.models import Resource, Subject
    from app.models.enums import ResourceType

    pdf = tmp_path / "TEST101" / "pyq" / "CAT1-2024.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"pdf")

    class FakeClient:
        def __init__(self):
            self.objects: dict[str, dict[str, object]] = {
                "TEST101/pyq/old.pdf": {"ContentLength": 10, "Metadata": {}}
            }
            self.uploaded: list[str] = []
            self.deleted: list[str] = []

        def head_object(self, *, Bucket, Key):
            if Key not in self.objects:
                from botocore.exceptions import ClientError

                raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
            return self.objects[Key]

        def upload_file(self, filename, bucket, key, ExtraArgs=None):
            self.uploaded.append(key)
            self.objects[key] = {
                "ContentLength": Path(filename).stat().st_size,
                "Metadata": (ExtraArgs or {}).get("Metadata", {}),
            }

        def delete_object(self, *, Bucket, Key):
            self.deleted.append(Key)
            self.objects.pop(Key, None)

    fake = FakeClient()
    monkeypatch.setattr("app.manage.storage_root", lambda: tmp_path)
    monkeypatch.setattr("app.services.storage.is_s3_backend", lambda: True)
    monkeypatch.setattr("app.services.storage.get_s3_client", lambda: fake)
    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: SimpleNamespace(s3_bucket="notes"),
    )

    with session_factory() as db:
        subject = db.query(Subject).filter_by(code="TEST101").one()
        db.add(
            Resource(
                subject_id=subject.id,
                type=ResourceType.pyq,
                title="Old",
                file_path="TEST101/pyq/old.pdf",
            )
        )
        db.commit()
        result = sync_files(db)

    assert result["uploaded"] == 1
    assert result["removed"] == 1
    assert fake.uploaded == ["TEST101/pyq/CAT1-2024.pdf"]
    assert fake.deleted == ["TEST101/pyq/old.pdf"]


def test_api_cache_headers(client):
    assert client.get("/api/v1/terms").headers["cache-control"] == (
        "public, max-age=0, s-maxage=300, stale-while-revalidate=600"
    )
    assert "cache-control" not in client.get("/api/v1/health").headers


def test_api_vary_origin_for_missing_allowed_and_disallowed_origins(client):
    no_origin = client.get("/api/v1/terms")
    assert "access-control-allow-origin" not in no_origin.headers
    assert no_origin.headers["vary"].lower().split(", ").count("origin") == 1

    allowed = client.get(
        "/api/v1/terms",
        headers={"Origin": "http://localhost:3000"},
    )
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert allowed.headers["vary"].lower().split(", ").count("origin") == 1

    disallowed = client.get(
        "/api/v1/terms",
        headers={"Origin": "https://not-allowed.example"},
    )
    assert "access-control-allow-origin" not in disallowed.headers
    assert disallowed.headers["vary"].lower().split(", ").count("origin") == 1


def test_confirmation_guard_requires_yes(monkeypatch):
    from app.manage import confirm_write

    settings = SimpleNamespace(
        database_url="postgresql+psycopg://user@db.example/app",
        s3_bucket="notes",
        storage_backend="s3",
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: settings)
    monkeypatch.setattr("builtins.input", lambda _: "no")
    with pytest.raises(SystemExit, match="Aborted"):
        confirm_write(False)
