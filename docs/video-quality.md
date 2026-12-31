# Improve Video Quality task

Create a task for a selected video and choose denoising, upscaling, motion interpolation, sharpening, color correction, and the final codec. Steps run in that order. The source stays in place; a successful task writes `<name>.enhanced.mp4` beside it. If that output already exists, the task fails instead of replacing it. Options and progress are stored with the queued task.

FFmpeg denoising, scaling, sharpening, color correction, and H.264/HEVC encoding work with the standard backend image. The Unraid image bundles isolated environments and executable adapters for the five AI models below. Model weights are downloaded separately into the persistent model directory.

## Model runners

The backend looks for one executable path per model:

| Model | Environment variable |
| --- | --- |
| FastDVDnet | `SCENEWHISPER_FASTDVDNET_RUNNER` |
| Real-ESRGAN | `SCENEWHISPER_REAL_ESRGAN_RUNNER` |
| BasicVSR++ | `SCENEWHISPER_BASICVSR_PP_RUNNER` |
| RIFE | `SCENEWHISPER_RIFE_RUNNER` |
| FILM | `SCENEWHISPER_FILM_RUNNER` |

Each runner is called directly, without a shell, as:

```text
runner --input INPUT_VIDEO --output OUTPUT_VIDEO --scale 2
```

The runner must write a video-only file at `OUTPUT_VIDEO`. Denoisers and upscalers preserve the source frame rate; interpolators multiply it. `--scale` is the spatial factor for upscalers and the frame multiplier for interpolation; denoisers may ignore it. SceneWhisper supplies the original audio during final encoding. Tasks using an unconfigured runner are rejected when queued with a clear error. Mount runner executables and weights into the backend container and set the relevant environment variables in Compose before choosing those models.

Model runners should detect scene cuts before interpolation; otherwise they can synthesize frames between unrelated shots. Review a short sample before processing a long video. The current task does not yet provide an in-app preview or a processing-time estimate.

## Settings downloads

Settings → Processing → Video quality models downloads publisher checkpoints and packages for FastDVDnet, Real-ESRGAN, BasicVSR++, RIFE, and FILM into `/opt/quality/models`. The download is retained across container rebuilds by the Compose mount. The UI shows download progress and reports model weight and runner status separately. Rebuilding and redeploying the Unraid image installs the runner environments while preserving downloaded weights.

RIFE and FILM model archives are unpacked into their expected package trees by the same Settings download flow. Downloading a checkpoint on a standard backend image does not install Python dependencies or create runner executables; use the Unraid image or provide executable paths and dependencies through the environment variables above.
