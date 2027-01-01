"""Model downloads should publish only complete checkpoints in the model volume."""

import io
import zipfile

from src import quality_model_downloads as downloads


class FakeResponse:
    def __init__(self, payload: bytes):
        self.body = io.BytesIO(payload)
        self.headers = {"Content-Length": str(len(payload))}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.body.close()

    def read(self, size):
        return self.body.read(size)


def test_download_publishes_complete_file(monkeypatch, tmp_path):
    monkeypatch.setenv("SCENEWHISPER_MODEL_DIR", str(tmp_path))
    payload = b"x" * (1024 * 1024 + 1)
    monkeypatch.setattr(downloads, "urlopen", lambda *_args, **_kwargs: FakeResponse(payload))
    downloads._jobs["fastdvdnet"] = {"state": "downloading", "percent": 0}

    downloads._download("fastdvdnet")

    assert (tmp_path / "fastdvdnet" / "model.pth").read_bytes() == payload
    assert not (tmp_path / "fastdvdnet" / "model.pth.part").exists()
    row = next(item for item in downloads.list_models() if item["id"] == "fastdvdnet")
    assert row["downloaded"] and row["state"] == "completed"


def test_list_models_reports_all_installed_runners(monkeypatch, tmp_path):
    monkeypatch.setenv("SCENEWHISPER_MODEL_DIR", str(tmp_path))
    for name in downloads.MODELS:
        runner = tmp_path / name
        runner.write_text("runner")
        monkeypatch.setenv(f"SCENEWHISPER_{name.upper()}_RUNNER", str(runner))

    assert {row["id"] for row in downloads.list_models() if row["runner_installed"]} == set(downloads.MODELS)


def test_short_download_is_not_published(monkeypatch, tmp_path):
    monkeypatch.setenv("SCENEWHISPER_MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(downloads, "urlopen", lambda *_args, **_kwargs: FakeResponse(b"invalid"))
    downloads._jobs["fastdvdnet"] = {"state": "downloading", "percent": 0}

    downloads._download("fastdvdnet")

    assert not list(tmp_path.rglob("*.pth"))
    assert not list(tmp_path.rglob("*.part"))
    assert downloads._jobs["fastdvdnet"]["state"] == "failed"


def test_rife_download_extracts_package_without_deleting_other_model_files(monkeypatch, tmp_path):
    monkeypatch.setenv("SCENEWHISPER_MODEL_DIR", str(tmp_path))
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("train_log/flownet.pkl", b"checkpoint")
        archive.writestr("train_log/RIFE_HDv3.py", b"# model definition")
    monkeypatch.setattr(downloads, "urlopen", lambda *_args, **_kwargs: FakeResponse(payload.getvalue()))
    model_root = tmp_path / "rife"
    model_root.mkdir()
    (model_root / "keep.txt").write_text("existing")
    downloads._jobs["rife"] = {"state": "downloading", "percent": 0}

    downloads._download("rife")

    assert (model_root / "flownet.pkl").read_bytes() == b"checkpoint"
    assert (model_root / "RIFE_HDv3.py").read_bytes() == b"# model definition"
    assert (model_root / "keep.txt").read_text() == "existing"
    assert downloads._jobs["rife"]["state"] == "completed"


def test_rife_rejects_html_download_response(monkeypatch, tmp_path):
    monkeypatch.setenv("SCENEWHISPER_MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(downloads, "urlopen", lambda *_args, **_kwargs: FakeResponse(b"<html>quota</html>" * 10000))
    downloads._jobs["rife"] = {"state": "downloading", "percent": 0}

    downloads._download("rife")

    assert not list(tmp_path.rglob("flownet.pkl"))
    assert downloads._jobs["rife"]["state"] == "failed"
    assert downloads._jobs["rife"]["error"] == "Model server did not return a ZIP archive"
