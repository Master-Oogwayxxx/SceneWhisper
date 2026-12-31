#!/usr/bin/env python3
"""MMagic BasicVSR++ adapter for the published REDS4 x4 checkpoint."""

import argparse
import subprocess
import tempfile
from pathlib import Path

import cv2
from mmagic.apis import MMagicInferencer

from runner_common import mux_audio, probe


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scale", type=int, choices=(2, 4), default=2)
    args = parser.parse_args()
    root = Path("/opt/quality/src/mmagic")
    config = root / "configs/basicvsr_pp/basicvsr-pp_c64n7_8xb1-600k_reds4.py"
    checkpoint = Path("/opt/quality/models/basicvsr_pp/basicvsr_plusplus_c64n7_8x1_600k_reds4_20210217-db622b2f.pth")
    if not config.is_file() or not checkpoint.is_file():
        raise FileNotFoundError("BasicVSR++ config or checkpoint is missing")
    metadata = probe(args.input)
    with tempfile.TemporaryDirectory(prefix="scenewhisper-basicvsr-") as temp:
        temp = Path(temp)
        result_dir = temp / "result"
        inferencer = MMagicInferencer(model_name="basicvsr_plusplus", model_config=str(config), model_ckpt=str(checkpoint), device="cuda:0")
        inferencer.infer(video=str(args.input), result_out_dir=str(result_dir))
        outputs = sorted(result_dir.rglob("*.png"))
        if not outputs:
            raise RuntimeError("BasicVSR++ did not write restored frames")
        ordered = temp / "ordered"
        ordered.mkdir()
        for index, image in enumerate(outputs, 1):
            frame = cv2.imread(str(image))
            if frame is None:
                raise RuntimeError(f"Could not read BasicVSR++ output {image}")
            if args.scale == 2:
                frame = cv2.resize(frame, (metadata["width"] * 2, metadata["height"] * 2), interpolation=cv2.INTER_LANCZOS4)
            cv2.imwrite(str(ordered / f"{index:08d}.png"), frame)
        silent = temp / "upscaled.mkv"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", f"{metadata['fps']:.9f}",
            "-i", str(ordered / "%08d.png"), "-an", "-c:v", "ffv1", str(silent),
        ], check=True)
        mux_audio(silent, args.input, args.output)


if __name__ == "__main__":
    main()
