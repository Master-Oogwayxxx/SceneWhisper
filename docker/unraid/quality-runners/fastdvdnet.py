#!/usr/bin/env python3
"""FastDVDnet adapter that denoises the submitted frames as-is."""

import argparse
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import torch

from runner_common import encode_frames, extract_frames, mux_audio, probe


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--noise-sigma", type=float, default=25.0, help="Expected noise standard deviation, from 0 to 255")
    args = parser.parse_args()
    root = Path("/opt/quality/src/fastdvdnet")
    weights = Path("/opt/quality/models/fastdvdnet/model.pth")
    if not (root / "models.py").is_file() or not weights.is_file():
        raise FileNotFoundError("FastDVDnet source or checkpoint is missing")
    if not 0 <= args.noise_sigma <= 255:
        raise ValueError("--noise-sigma must be between 0 and 255")
    sys.path.insert(0, str(root))
    from fastdvdnet import denoise_seq_fastdvdnet
    from models import FastDVDnet

    metadata = probe(args.input)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = FastDVDnet(num_input_frames=5).to(device)
    checkpoint = torch.load(weights, map_location=device)
    if isinstance(checkpoint, dict) and "state_dict" in checkpoint:
        checkpoint = checkpoint["state_dict"]
    checkpoint = {key.removeprefix("module."): value for key, value in checkpoint.items()}
    model.load_state_dict(checkpoint)
    model.eval()

    with tempfile.TemporaryDirectory(prefix="scenewhisper-fastdvdnet-") as temp:
        temp = Path(temp)
        extracted = extract_frames(args.input, temp / "source")
        input_frames = []
        for path in extracted:
            frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if frame is None:
                raise RuntimeError(f"Could not read extracted frame {path}")
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)
            input_frames.append(torch.from_numpy(rgb.astype(np.float32) / 255.0))
        sequence = torch.stack(input_frames).to(device)
        noise_std = torch.tensor([args.noise_sigma / 255.0], device=device)
        # The upstream benchmark adds synthetic noise to clean references. Here
        # the real decoded frames are the noisy observations, so pass them direct.
        with torch.inference_mode():
            denoised = denoise_seq_fastdvdnet(sequence, noise_std, 5, model).cpu()
        output_frames = temp / "output"
        output_frames.mkdir()
        for index, frame in enumerate(denoised, 1):
            rgb = (frame.clamp(0, 1).numpy().transpose(1, 2, 0) * 255.0 + 0.5).astype(np.uint8)
            cv2.imwrite(str(output_frames / f"{index:08d}.png"), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        silent = temp / "denoised.mkv"
        encode_frames(output_frames, silent, metadata["fps"], scale=args.scale)
        mux_audio(silent, args.input, args.output)


if __name__ == "__main__":
    main()
