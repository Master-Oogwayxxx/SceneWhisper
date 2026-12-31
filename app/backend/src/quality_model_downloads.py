"""Download approved quality checkpoints to the persistent model volume."""

import asyncio
import os
import shutil
import threading
from pathlib import Path
from urllib.request import Request, urlopen


# Direct checkpoints and model packages are stored under the persistent model
# volume. RIFE archives are unpacked into the runner's expected tree.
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
        # Google Drive applies shared daily quotas and sometimes responds with
        # an HTML confirmation page instead of the model archive. Use the
        # public Hugging Face mirror's direct file endpoint for reliable ZIPs.
        "url": "https://huggingface.co/r3gm/RIFE/resolve/main/RIFEv4.25_0919.zip?download=true",
        "filename": "RIFEv4.25_0919.zip",
        "archive": True,
        "source": "https://github.com/hzwer/Practical-RIFE#installation",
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
        if key == "real_esrgan":
            bundled = Path("/opt/quality/runners/real_esrgan")
            # The development source tree contains the Python adapter; the
            # packaged image replaces it with an executable wrapper.
            source_tree = Path(__file__).resolve().parents[3] / "docker" / "unraid" / "quality-runners" / "real_esrgan.py"
            if not runner and bundled.is_file():
                runner = str(bundled)
            elif not runner and source_tree.is_file():
                runner = str(source_tree)
        if not runner or not Path(runner).is_file():
            runner = None
        destination = _destination(key) if spec["url"] else None
        if spec.get("archive"):
            downloaded = any((_model_dir() / key).rglob("flownet.pkl"))
        else:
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
        if received < _MIN_BYTES and not spec.get("archive") or length and received != length:
            raise ValueError("Model download was incomplete or invalid")
        if spec.get("archive"):
            import zipfile

            staging = destination.parent / f".{model}-extracting"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(staging, ignore_errors=True)
            staging.mkdir()
            if not zipfile.is_zipfile(part):
                raise ValueError("Model server did not return a ZIP archive")
            with zipfile.ZipFile(part) as archive:
                root = staging.resolve()
                for entry in archive.infolist():
                    target = (staging / entry.filename).resolve()
                    if root not in target.parents and target != root:
                        raise ValueError("Model archive contains an unsafe path")
                archive.extractall(staging)
            candidates = list(staging.rglob("flownet.pkl" if model == "rife" else "saved_model.pb"))
            if not candidates:
                raise ValueError("Downloaded archive does not contain the expected model files")
            target_root = _model_dir() / model
            # Keep the Python model definitions and checkpoint together; the
            # RIFE CLI imports its architecture from the downloaded package.
            package_root = candidates[0].parent
            for item in package_root.iterdir():
                final_item = target_root / item.name
                if item.is_dir():
                    shutil.copytree(item, final_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, final_item)
            shutil.rmtree(staging, ignore_errors=True)
            part.unlink(missing_ok=True)
        else:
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
    if model == "rife" and any((_model_dir() / model).rglob("flownet.pkl")):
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
