FROM node:20-slim AS frontend-build

WORKDIR /app/frontend

ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL

COPY app/frontend/package*.json ./
RUN npm ci

COPY app/frontend ./
RUN npm run build

FROM nvidia/cuda:12.2.0-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    HF_HUB_ENABLE_HF_TRANSFER=1 \
    VIDEO_STORAGE_PATH=/videos \
    DB_STORAGE_PATH=/data \
    ALLOWED_ORIGINS=*

RUN apt-get update && apt-get install -y \
    python3.11 \
    python3-pip \
    python3.11-venv \
    git \
    ffmpeg \
    curl \
    gzip \
    nginx \
    supervisor \
    tzdata \
    && rm -f /etc/nginx/sites-enabled/default /etc/nginx/sites-available/default \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

COPY app/backend/requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python3.11 -m pip install --no-cache-dir -r requirements.txt \
    && python3.11 -m pip install --no-cache-dir hf_transfer

# Keep Real-ESRGAN dependencies isolated from the FastAPI worker environment.
RUN python3.11 -m venv /opt/quality/envs/real_esrgan \
    && /opt/quality/envs/real_esrgan/bin/pip install --no-cache-dir \
       torch torchvision --index-url https://download.pytorch.org/whl/cu121 \
    && /opt/quality/envs/real_esrgan/bin/pip install --no-cache-dir \
       realesrgan==0.3.0 basicsr==1.4.2 opencv-python-headless

# Each AI project keeps an isolated runtime because they pin different Torch,
# TensorFlow, OpenMMLab, and frame-loader dependencies.
RUN python3.11 -m venv /opt/quality/envs/quality_torch \
    && /opt/quality/envs/quality_torch/bin/pip install --no-cache-dir \
       torch torchvision --index-url https://download.pytorch.org/whl/cu121 \
    && /opt/quality/envs/quality_torch/bin/pip install --no-cache-dir \
       opencv-python-headless numpy tqdm scikit-image

RUN python3.11 -m venv /opt/quality/envs/film \
    && /opt/quality/envs/film/bin/pip install --no-cache-dir \
       tensorflow==2.15.1 gin-config tqdm

RUN python3.11 -m venv /opt/quality/envs/basicvsr_pp \
    && /opt/quality/envs/basicvsr_pp/bin/pip install --no-cache-dir \
       torch torchvision --index-url https://download.pytorch.org/whl/cu121 \
    && /opt/quality/envs/basicvsr_pp/bin/pip install --no-cache-dir \
       openmim opencv-python-headless \
    && /opt/quality/envs/basicvsr_pp/bin/mim install 'mmcv>=2.0.0' mmengine mmagic

RUN mkdir -p /opt/quality/src /opt/quality/runners /opt/quality/models \
    && git clone --depth 1 https://github.com/hzwer/Practical-RIFE.git /opt/quality/src/rife \
    && git clone --depth 1 https://github.com/m-tassano/fastdvdnet.git /opt/quality/src/fastdvdnet \
    && git clone --depth 1 https://github.com/google-research/frame-interpolation.git /opt/quality/src/film \
    && git clone --depth 1 https://github.com/open-mmlab/mmagic.git /opt/quality/src/mmagic \
    && /opt/quality/envs/quality_torch/bin/pip install --no-cache-dir \
       'numpy<=1.26.4' scikit-image moviepy sk-video \
    && /opt/quality/envs/basicvsr_pp/bin/pip install --no-cache-dir \
       -e /opt/quality/src/mmagic

COPY app/backend ./
COPY docker/unraid/quality-runners/real_esrgan.py /app/quality-runners/real_esrgan.py
COPY docker/unraid/quality-runners/runner_common.py /app/quality-runners/runner_common.py
COPY docker/unraid/quality-runners/fastdvdnet.py /app/quality-runners/fastdvdnet.py
COPY docker/unraid/quality-runners/rife.py /app/quality-runners/rife.py
COPY docker/unraid/quality-runners/film.py /app/quality-runners/film.py
COPY docker/unraid/quality-runners/basicvsr_pp.py /app/quality-runners/basicvsr_pp.py
RUN mkdir -p /opt/quality/models/real_esrgan \
    && printf '%s\n' '#!/bin/sh' 'set -eu' 'exec /opt/quality/envs/real_esrgan/bin/python /app/quality-runners/real_esrgan.py "$@"' > /opt/quality/runners/real_esrgan \
    && printf '%s\n' '#!/bin/sh' 'set -eu' 'exec /opt/quality/envs/quality_torch/bin/python /app/quality-runners/fastdvdnet.py "$@"' > /opt/quality/runners/fastdvdnet \
    && printf '%s\n' '#!/bin/sh' 'set -eu' 'exec /opt/quality/envs/quality_torch/bin/python /app/quality-runners/rife.py "$@"' > /opt/quality/runners/rife \
    && printf '%s\n' '#!/bin/sh' 'set -eu' 'PYTHONPATH=/opt/quality/src/film exec /opt/quality/envs/film/bin/python /app/quality-runners/film.py "$@"' > /opt/quality/runners/film \
    && printf '%s\n' '#!/bin/sh' 'set -eu' 'PYTHONPATH=/opt/quality/src/mmagic exec /opt/quality/envs/basicvsr_pp/bin/python /app/quality-runners/basicvsr_pp.py "$@"' > /opt/quality/runners/basicvsr_pp \
    && chmod 755 /opt/quality/runners/real_esrgan /opt/quality/runners/fastdvdnet /opt/quality/runners/rife /opt/quality/runners/film /opt/quality/runners/basicvsr_pp
COPY --from=frontend-build /app/frontend/dist /usr/share/nginx/html
COPY docker/unraid/nginx.conf /etc/nginx/conf.d/default.conf
COPY docker/unraid/supervisord.conf /etc/supervisor/conf.d/scenewhisper.conf

EXPOSE 80

CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/scenewhisper.conf"]
