"""Model downloads should publish only complete checkpoints in the model volume."""

import io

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


def test_short_download_is_not_published(monkeypatch, tmp_path):
    monkeypatch.setenv("SCENEWHISPER_MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(downloads, "urlopen", lambda *_args, **_kwargs: FakeResponse(b"invalid"))
    downloads._jobs["fastdvdnet"] = {"state": "downloading", "percent": 0}

    downloads._download("fastdvdnet")

    assert not list(tmp_path.rglob("*.pth"))
    assert not list(tmp_path.rglob("*.part"))
    assert downloads._jobs["fastdvdnet"]["state"] == "failed"
