#!/usr/bin/env python3
"""Google FILM adapter using the publisher's SavedModel interpolator."""

import argparse
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from eval import interpolator, util

from runner_common import extract_frames, mux_audio, probe


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scale", type=int, choices=(2, 4), default=2)
    args = parser.parse_args()
    model = Path("/opt/quality/models/film/film_net/Style/saved_model")
    if not (model / "saved_model.pb").is_file():
        raise FileNotFoundError(f"FILM SavedModel is missing: {model}")
    metadata = probe(args.input)
    multiplier = args.scale
    recursion = 1 if multiplier == 2 else 2
    film = interpolator.Interpolator(str(model), None)
    with tempfile.TemporaryDirectory(prefix="scenewhisper-film-") as temp:
        temp = Path(temp)
        frames = extract_frames(args.input, temp / "source")
        destination = temp / "output"
        destination.mkdir()
        # The publisher utility streams each source pair and includes both endpoints.
        for output_index, frame in enumerate(util.interpolate_recursively_from_files(
            [str(path) for path in frames], recursion, film
        ), 1):
            rgb = np.clip(np.asarray(frame) * 255.0 + 0.5, 0, 255).astype(np.uint8)
            cv2.imwrite(str(destination / f"{output_index:08d}.png"), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        video = temp / "film.mkv"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate",
            f"{metadata['fps'] * multiplier:.9f}", "-i", str(destination / "%08d.png"),
            "-an", "-c:v", "ffv1", str(video),
        ], check=True)
        mux_audio(video, args.input, args.output)


if __name__ == "__main__":
    main()
