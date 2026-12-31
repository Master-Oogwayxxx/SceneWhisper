#!/usr/bin/env python3
"""Practical-RIFE adapter for the published 4.25 model package."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from runner_common import mux_audio


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scale", type=int, choices=(2, 4), default=2)
    args = parser.parse_args()
    root = Path("/opt/quality/src/rife")
    model_root = Path("/opt/quality/models/rife")
    if not (root / "inference_video.py").is_file():
        raise FileNotFoundError("Practical-RIFE source or model package is missing")
    checkpoints = list(model_root.rglob("flownet.pkl"))
    if not checkpoints:
        raise FileNotFoundError("Practical-RIFE source or model package is missing")
    model_dir = checkpoints[0].parent
    # Practical-RIFE imports its architecture as train_log.RIFE_HDv3.
    package = root / "train_log"
    if not (package / "RIFE_HDv3.py").is_file():
        package.mkdir(parents=True, exist_ok=True)
        for item in model_dir.glob("*.py"):
            shutil.copy2(item, package / item.name)
        (package / "__init__.py").touch()
    if not (package / "RIFE_HDv3.py").is_file():
        raise FileNotFoundError("RIFE archive is missing RIFE_HDv3.py")
    with tempfile.TemporaryDirectory(prefix="scenewhisper-rife-") as temp:
        temp_output = Path(temp) / "rife.mp4"
        subprocess.run([
            "/opt/quality/envs/quality_torch/bin/python", str(root / "inference_video.py"),
            "--video", str(Path(args.input).resolve()), "--output", str(temp_output),
            "--model", str(model_dir), "--multi", str(args.scale),
        ], check=True, cwd=root)
        if not temp_output.is_file():
            raise RuntimeError("RIFE did not create its requested output")
        mux_audio(temp_output, args.input, args.output)


if __name__ == "__main__":
    main()
