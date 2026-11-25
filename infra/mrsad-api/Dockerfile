# syntax=docker/dockerfile:1.7
# Mrsad API (marsad/backend + the mrsad_ml inference package), CPU only.
# Build context: the repository root (see the root .dockerignore).
#
#   docker build -f infra/mrsad-api/Dockerfile -t mrsad-api .
#
# No data, no secrets and no team checkpoint are in this image. It holds only two public, stock
# model files, each checked against a fixed SHA-256:
#   - facenet-pytorch's VGGFace2 weights (the model in use, D-ML-7). Their SHA-256 IS the
#     `model_version` every stored embedding carries, so a different file would make every
#     enrolled student unrecognisable; the build fails instead.
#   - Ultralytics' stock yolo11n.pt (COCO, AGPL-3.0; proctoring, D-ML-4).

ARG PYTHON_IMAGE=python:3.13.7-slim-bookworm

# ---- 1. the two stock weight files, verified --------------------------------------------------
FROM ${PYTHON_IMAGE} AS weights
ARG VGGFACE2_URL=https://github.com/timesler/facenet-pytorch/releases/download/v2.2.9/20180402-114759-vggface2.pt
ARG VGGFACE2_SHA256=281cebca8662831adb987a874bdcb36e73f5b1c6dc5ee5878f305e985625d99b
ARG YOLO_URL=https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ARG YOLO_SHA256=0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1
RUN python - <<'EOF'
import hashlib, os, time, urllib.request
os.makedirs("/models/checkpoints", exist_ok=True)
for url, digest, target in [
    (os.environ["VGGFACE2_URL"], os.environ["VGGFACE2_SHA256"],
     "/models/checkpoints/20180402-114759-vggface2.pt"),
    (os.environ["YOLO_URL"], os.environ["YOLO_SHA256"], "/models/yolo11n.pt"),
]:
    name = os.path.basename(target)
    for attempt in range(1, 6):  # GitHub release downloads are sometimes cut short
        try:
            urllib.request.urlretrieve(url, target)
            with open(target, "rb") as handle:
                actual = hashlib.sha256(handle.read()).hexdigest()
            if actual == digest:
                print(f"verified {name}")
                break
            print(f"{name}: SHA-256 {actual} != expected {digest} (attempt {attempt})")
        except OSError as exc:
            print(f"{name}: download failed (attempt {attempt}): {exc}")
        time.sleep(5 * attempt)
    else:
        raise SystemExit(f"{name}: could not download a file with the expected SHA-256")
EOF

# ---- 2. dependencies, in a virtualenv that is copied whole ------------------------------------
FROM ${PYTHON_IMAGE} AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /build
COPY marsad/backend/requirements.txt marsad/backend/requirements-ml.txt \
     marsad/backend/requirements-nodeps.txt ./
COPY infra/mrsad-api/requirements-deploy.txt ./
# The same three steps as marsad/backend/README (torch from the CPU index; facenet-pytorch
# --no-deps on purpose), then the pinned Ultralytics set, also --no-deps.
RUN pip install -r requirements.txt \
 && pip install -r requirements-ml.txt \
 && pip install --no-deps -r requirements-nodeps.txt \
 && pip install --no-deps -r requirements-deploy.txt
COPY marsad/ML/pyproject.toml /build/ML/pyproject.toml
COPY marsad/ML/mrsad_ml /build/ML/mrsad_ml
RUN pip install --no-deps /build/ML \
 && python -c "import mrsad_ml, fastapi, torch, facenet_pytorch, ultralytics, cv2, imageio_ffmpeg; print('imports ok', torch.__version__)"

# ---- 3. runtime ---------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    HOME=/home/mrsad \
    # Ultralytics and matplotlib write small settings/cache files; keep them off the image.
    YOLO_CONFIG_DIR=/tmp/ultralytics \
    MPLCONFIGDIR=/tmp/matplotlib \
    YOLO_OFFLINE=1 \
    YOLO_WEIGHTS=/opt/models/yolo11n.pt \
    CLIP_STORAGE_DIR=/data/clips \
    PORT=8000
RUN groupadd --system --gid 10001 mrsad \
 && useradd --system --uid 10001 --gid mrsad --home-dir /home/mrsad --create-home mrsad
COPY --from=deps /opt/venv /opt/venv
# facenet-pytorch looks for its weights in ~/.cache/torch/checkpoints (no TORCH_HOME set), and so
# does mrsad_ml's vggface2_cache_path(): the file is placed exactly there, read-only.
COPY --from=weights --chown=root:root /models/checkpoints /home/mrsad/.cache/torch/checkpoints
COPY --from=weights --chown=root:root /models/yolo11n.pt /opt/models/yolo11n.pt
WORKDIR /app
COPY marsad/backend/alembic.ini ./alembic.ini
COPY marsad/backend/alembic ./alembic
COPY marsad/backend/app ./app
COPY --chmod=0755 infra/mrsad-api/entrypoint.sh /usr/local/bin/mrsad-entrypoint
RUN python -m compileall -q app alembic
EXPOSE 8000
# The entrypoint starts as root only to hand the clip volume to the mrsad user, then drops to it.
ENTRYPOINT ["/usr/local/bin/mrsad-entrypoint"]
# ONE worker: the ticker, the limiters, the live sessions, the inference pool and the event hub
# are in-process state (marsad/CLAUDE.md "Runtime"). Proxy headers are trusted only from
# FORWARDED_ALLOW_IPS (uvicorn reads that variable itself), never from "*".
CMD ["sh", "-c", "exec uvicorn app.main:app --host :: --port \"${PORT}\" --workers 1 --proxy-headers --timeout-graceful-shutdown 20"]
