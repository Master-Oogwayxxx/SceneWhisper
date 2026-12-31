"""Validated video-quality pipelines and cancellable media execution."""

import asyncio
import os
import shutil
import threading
from pathlib import Path
from typing import Awaitable, Callable, Literal

from pydantic import BaseModel, Field, model_validator


class QualityConfig(BaseModel):
    denoise: Literal["off", "ffmpeg", "fastdvdnet"] = "off"
    denoise_strength: int = Field(5, ge=1, le=20)
    upscale: Literal["off", "ffmpeg", "real_esrgan", "basicvsr_pp"] = "off"
    scale: Literal[2, 4] = 2
    motion: Literal["off", "rife", "film"] = "off"
    motion_multiplier: Literal[2, 4] = 2
    sharpen: bool = False
    color: bool = False
    codec: Literal["h264", "hevc"] = "h264"
    quality: int = Field(20, ge=16, le=32)

    @model_validator(mode="after")
    def require_step(self):
        if not any((self.denoise != "off", self.upscale != "off", self.motion != "off", self.sharpen, self.color)):
            raise ValueError("Select at least one quality step")
        return self


def parse_quality_config(raw: str | None) -> QualityConfig:
    if not raw:
        raise ValueError("Video quality options are required")
    return QualityConfig.model_validate_json(raw)


MODEL_NAMES = ("fastdvdnet", "real_esrgan", "basicvsr_pp", "rife", "film")


def available_models() -> dict[str, bool]:
    """Report only runners that have been explicitly installed by the host."""
    return {
        name: bool(path and Path(path).is_file())
        for name in MODEL_NAMES
        for path in (os.getenv(f"SCENEWHISPER_{name.upper()}_RUNNER"),)
    }


def validate_runners(config: QualityConfig) -> None:
    available = available_models()
    missing = [name for name in (config.denoise, config.upscale, config.motion) if name in available and not available[name]]
    if missing:
        raise ValueError("Model runner not installed: " + ", ".join(missing))


async def _run_command(args: list[str], cancel_event: threading.Event, cwd: Path | None = None) -> None:
    proc = await asyncio.create_subprocess_exec(*args, cwd=cwd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    # Drain stderr while the child runs; a full pipe otherwise blocks cancellation.
    stderr_task = asyncio.create_task(proc.stderr.read())
    try:
        while proc.returncode is None:
            if cancel_event.is_set():
                proc.terminate()
                await proc.wait()
                raise asyncio.CancelledError()
            try:
                await asyncio.wait_for(proc.wait(), timeout=0.25)
            except asyncio.TimeoutError:
                pass
        error = (await stderr_task).decode(errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(f"{Path(args[0]).name} exited {proc.returncode}: {error[-3000:]}")
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        if not stderr_task.done():
            stderr_task.cancel()
            await asyncio.gather(stderr_task, return_exceptions=True)


async def _model_step(model: str, source: Path, target: Path, cancel_event: threading.Event, *, scale: int = 2) -> None:
    """Invoke a configured model runner with a stable file-to-file contract.

    Runners accept --input, --output, and --scale. Denoisers and upscalers
    preserve frame rate; interpolators multiply it. All write playable video.
    Site owners install models separately
    because their weights and runtimes are large and hardware-specific.
    """
    variable = f"SCENEWHISPER_{model.upper()}_RUNNER"
    executable = os.getenv(variable)
    if not executable or not Path(executable).is_file():
        raise RuntimeError(f"{model} requires {variable} to point to an installed model runner")
    await _run_command([executable, "--input", str(source), "--output", str(target), "--scale", str(scale)], cancel_event)
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError(f"{model} runner did not produce a video: {target}")


async def run_quality_pipeline(
    source: Path,
    config: QualityConfig,
    cancel_event: threading.Event,
    progress: Callable[[float], Awaitable[None]],
) -> Path:
    """Run selected steps into temporary files and publish only a complete result."""
    output = source.with_name(f"{source.stem}.enhanced.mp4")
    if output.exists():
        raise FileExistsError(f"Output already exists: {output.name}")
    work = source.parent / f".{source.stem}.quality-{os.getpid()}-{id(cancel_event)}"
    work.mkdir()
    current = source
    steps: list[tuple[str, str | None]] = []
    if config.denoise != "off":
        steps.append(("denoise", config.denoise))
    if config.upscale != "off":
        steps.append(("upscale", config.upscale))
    if config.sharpen or config.color:
        steps.append(("finish", None))
    if config.motion != "off":
        steps.append(("motion", config.motion))
    try:
        for index, (kind, method) in enumerate(steps):
            target = work / f"step-{index}.mkv"
            if method in ("fastdvdnet", "real_esrgan", "basicvsr_pp", "rife", "film"):
                await _model_step(method, current, target, cancel_event, scale=config.scale if kind == "upscale" else config.motion_multiplier)
            else:
                filters: list[str] = []
                if kind == "denoise":
                    filters.append(f"hqdn3d={config.denoise_strength}")
                if kind == "upscale":
                    filters.append(f"scale=iw*{config.scale}:ih*{config.scale}:flags=lanczos")
                if kind == "finish":
                    if config.color:
                        filters.append("eq=contrast=1.04:saturation=1.04")
                    if config.sharpen:
                        filters.append("unsharp=5:5:0.5")
                await _run_command(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(current), "-map", "0:v:0", "-an", "-vf", ",".join(filters), "-c:v", "ffv1", str(target)], cancel_event)
            current = target
            await progress(90 * (index + 1) / len(steps))
        final_temp = work / "final.mp4"
        encoder = "libx264" if config.codec == "h264" else "libx265"
        # Audio comes from the source because model runners only transform video.
        await _run_command(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(current), "-i", str(source), "-map", "0:v:0", "-map", "1:a?", "-c:v", encoder, "-crf", str(config.quality), "-preset", "medium", "-c:a", "copy", "-movflags", "+faststart", str(final_temp)], cancel_event)
        if cancel_event.is_set():
            raise asyncio.CancelledError()
        if not final_temp.is_file() or final_temp.stat().st_size == 0:
            raise RuntimeError("Quality pipeline produced no output")
        final_temp.replace(output)
        await progress(100)
        return output
    finally:
        # Intermediate frames and encodes may be very large; remove them on all exits.
        await asyncio.to_thread(shutil.rmtree, work, True)
