"""Quality settings and a small real FFmpeg pipeline smoke test."""

import asyncio
import shutil
import subprocess
import threading

import pytest

from src.quality import QualityConfig, parse_quality_config, run_quality_pipeline


def test_quality_options_require_a_step():
    with pytest.raises(ValueError, match="Select at least one"):
        QualityConfig()
    assert parse_quality_config('{"denoise":"ffmpeg"}').denoise == "ffmpeg"
    with pytest.raises(ValueError):
        parse_quality_config('{"upscale":"unknown"}')


@pytest.mark.asyncio
async def test_ffmpeg_quality_pipeline_keeps_source_and_publishes_output(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg is not installed")
    source = tmp_path / "sample.mp4"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
        "-i", "testsrc2=size=64x48:rate=8", "-t", "0.5", "-c:v", "libx264",
        str(source),
    ], check=True)
    updates = []

    async def progress(value):
        updates.append(value)

    output = await run_quality_pipeline(source, QualityConfig(denoise="ffmpeg"), threading.Event(), progress)
    assert source.exists()
    assert output.exists() and output.stat().st_size > 0
    assert updates[-1] == 100
    assert not list(tmp_path.glob(".*.quality-*"))
    with pytest.raises(FileExistsError):
        await run_quality_pipeline(source, QualityConfig(denoise="ffmpeg"), threading.Event(), progress)
