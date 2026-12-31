#!/usr/bin/env python3
"""SceneWhisper adapter for the official Real-ESRGAN frame-restoration model."""

import argparse
import subprocess
import tempfile
from pathlib import Path

import torch
import cv2
from realesrgan import RealESRGANer
from realesrgan.archs.srvgg_arch import SRVGGNetCompact


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scale", type=int, choices=(2, 4), default=2)
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    weight_path = Path("/opt/quality/models/real_esrgan/realesr-general-x4v3.pth")
    if not weight_path.is_file():
        raise FileNotFoundError(f"Real-ESRGAN weights are missing: {weight_path}")

    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open input video: {input_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) * args.scale
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) * args.scale
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # The downloaded general x4v3 checkpoint uses the compact SRVGG architecture.
    model = SRVGGNetCompact(
        num_in_ch=3,
        num_out_ch=3,
        num_feat=64,
        num_conv=32,
        upscale=4,
        act_type="prelu",
    )
    enhancer = RealESRGANer(
        scale=4,
        model_path=str(weight_path),
        model=model,
        tile=256,
        tile_pad=10,
        pre_pad=0,
        half=torch.cuda.is_available(),
        dni_weight=None,
    )

    with tempfile.TemporaryDirectory(prefix="scenewhisper-esrgan-") as temp_dir:
        silent_path = Path(temp_dir) / "enhanced.mp4"
        writer = cv2.VideoWriter(
            str(silent_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
        )
        if not writer.isOpened():
            raise RuntimeError("Could not create Real-ESRGAN intermediate video")
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                enhanced, _ = enhancer.enhance(frame, outscale=args.scale)
                if (enhanced.shape[1], enhanced.shape[0]) != (width, height):
                    enhanced = cv2.resize(enhanced, (width, height), interpolation=cv2.INTER_LANCZOS4)
                writer.write(enhanced)
        finally:
            cap.release()
            writer.release()
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(silent_path), "-i", str(input_path), "-map", "0:v:0",
                "-map", "1:a?", "-c:v", "ffv1", "-c:a", "copy", "-shortest", str(output_path),
            ],
            check=True,
        )


if __name__ == "__main__":
    main()
