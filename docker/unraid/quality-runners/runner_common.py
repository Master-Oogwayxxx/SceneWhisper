"""Shared frame extraction and encoding helpers for quality model adapters."""

import json
import subprocess
from pathlib import Path


def probe(path: str | Path) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,avg_frame_rate", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    numerator, denominator = stream.get("avg_frame_rate", "24/1").split("/")
    fps = float(numerator) / max(1.0, float(denominator))
    return {"width": int(stream["width"]), "height": int(stream["height"]), "fps": fps, "duration": float(data.get("format", {}).get("duration", 0))}


def extract_frames(source: str | Path, directory: str | Path) -> list[Path]:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-map", "0:v:0", "-vsync", "0", str(directory / "%08d.png")], check=True)
    return sorted(directory.glob("*.png"))


def encode_frames(frames: str | Path, output: str | Path, fps: float, scale: int = 1) -> None:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", f"{fps:.9f}", "-i", str(Path(frames) / "%08d.png")]
    if scale != 1:
        command.extend(["-vf", f"scale=iw*{scale}:ih*{scale}:flags=lanczos"])
    command.extend(["-an", "-c:v", "ffv1", str(output)])
    subprocess.run(command, check=True)


def mux_audio(video: str | Path, original: str | Path, output: str | Path) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-i", str(original), "-map", "0:v:0", "-map", "1:a?", "-c:v", "ffv1", "-c:a", "copy", "-shortest", str(output)], check=True)
