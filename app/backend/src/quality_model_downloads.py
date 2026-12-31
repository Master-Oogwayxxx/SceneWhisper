"""Download approved quality checkpoints to the persistent model volume."""

import asyncio
import os
import threading
from pathlib import Path
from urllib.request import Request, urlopen


# Only publisher-hosted, direct checkpoint files are downloaded automatically.
# RIFE and FILM publish model packages through Google Drive, which need manual
# extraction and matching runtime code rather than a single checkpoint file.
MODELS = {
    "fastdvdnet": {
        "name": "FastDVDnet",
        "url": "https://raw.githubusercontent.com/m-tassano/fastdvdnet/master/model.pth",
        "filename": "model.pth",
        "source": "https://github.com/m-tassano/fastdvdnet",
    },
    "real_esrgan": {
        "name": "Real-ESRGAN",
        "url": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth",
        "filename": "realesr-general-x4v3.pth",
        "source": "https://github.com/xinntao/Real-ESRGAN/blob/master/docs/model_zoo.md",
    },
    "basicvsr_pp": {
        "name": "BasicVSR++",
        "url": "https://download.openmmlab.com/mmediting/restorers/basicvsr_plusplus/basicvsr_plusplus_c64n7_8x1_600k_reds4_20210217-db622b2f.pth",
        "filename": "basicvsr_plusplus_c64n7_8x1_600k_reds4_20210217-db622b2f.pth",
        "source": "https://github.com/open-mmlab/mmagic/blob/main/configs/basicvsr_pp/README.md",
    },
    "rife": {
        "name": "RIFE",
        "url": None,
        "source": "https://github.com/hzwer/Practical-RIFE#installation",
    },
    "film": {
        "name": "FILM",
        "url": None,
        "source": "https://github.com/google-research/frame-interpolation#pre-trained-models",
    },
}

_MAX_BYTES = 2 * 1024 * 1024 * 1024
_MIN_BYTES = 1024 * 1024
_jobs: dict[str, dict] = {}
_lock = threading.Lock()
_tasks: set[asyncio.Task] = set()


def _model_dir() -> Path:
    return Path(os.getenv("SCENEWHISPER_MODEL_DIR", "/opt/quality/models"))


def _destination(model: str) -> Path:
    return _model_dir() / model / MODELS[model]["filename"]


def list_models() -> list[dict]:
    """Report weights and runner readiness independently for the Settings UI."""
    with _lock:
        jobs = {key: value.copy() for key, value in _jobs.items()}
    result = []
    for key, spec in MODELS.items():
        runner = os.getenv(f"SCENEWHISPER_{key.upper()}_RUNNER")
        destination = _destination(key) if spec["url"] else None
        downloaded = bool(destination and destination.is_file() and destination.stat().st_size >= _MIN_BYTES)
        job = jobs.get(key, {})
        result.append({
            "id": key,
            "name": spec["name"],
            "source_url": spec["source"],
            "downloadable": bool(spec["url"]),
            "downloaded": downloaded,
            "runner_installed": bool(runner and Path(runner).is_file()),
            "state": job.get("state", "idle"),
            "percent": job.get("percent"),
            "error": job.get("error"),
        })
    return result


def _download(model: str) -> None:
    spec = MODELS[model]
    destination = _destination(model)
    part = destination.with_suffix(destination.suffix + ".part")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        request = Request(spec["url"], headers={"User-Agent": "SceneWhisper/1.0"})
        with urlopen(request, timeout=30) as response, part.open("wb") as output:
            length = int(response.headers.get("Content-Length") or 0)
            if length > _MAX_BYTES:
                raise ValueError("Model file exceeds the 2 GB download limit")
            received = 0
            while chunk := response.read(1024 * 1024):
                received += len(chunk)
                if received > _MAX_BYTES:
                    raise ValueError("Model file exceeds the 2 GB download limit")
                output.write(chunk)
                with _lock:
                    _jobs[model]["percent"] = min(99, round(100 * received / length)) if length else None
        if received < _MIN_BYTES or length and received != length:
            raise ValueError("Model download was incomplete or invalid")
        part.replace(destination)
        with _lock:
            _jobs[model] = {"state": "completed", "percent": 100, "error": None}
    except Exception as exc:
        part.unlink(missing_ok=True)
        with _lock:
            _jobs[model] = {"state": "failed", "percent": None, "error": str(exc)}


async def start_download(model: str) -> dict:
    if model not in MODELS:
        raise ValueError("Unknown quality model")
    if not MODELS[model]["url"]:
        raise ValueError("This model requires manual installation from its publisher")
    destination = _destination(model)
    if destination.is_file() and destination.stat().st_size >= _MIN_BYTES:
        return {"state": "completed"}
    with _lock:
        if _jobs.get(model, {}).get("state") == "downloading":
            return {"state": "downloading"}
        _jobs[model] = {"state": "downloading", "percent": 0, "error": None}
    # The task is retained by the event loop while the blocking transfer runs
    # in a thread; Settings can poll independently of the initiating request.
    task = asyncio.create_task(asyncio.to_thread(_download, model))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"state": "downloading"}
