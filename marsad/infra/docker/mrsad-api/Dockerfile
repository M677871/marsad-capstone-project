# syntax=docker/dockerfile:1.7
ARG PYTHON_IMAGE=python:3.13.7-slim-bookworm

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
    for attempt in range(1, 6):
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

FROM ${PYTHON_IMAGE} AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=10
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /build
COPY marsad/backend/requirements.txt marsad/backend/requirements-ml.txt \
     marsad/backend/requirements-nodeps.txt ./
COPY marsad/infra/docker/mrsad-api/requirements-deploy.txt ./
RUN pip install -r requirements.txt \
 && pip install -r requirements-ml.txt \
 && pip install --no-deps -r requirements-nodeps.txt \
 && pip install --no-deps -r requirements-deploy.txt
COPY marsad/ML/pyproject.toml /build/ML/pyproject.toml
COPY marsad/ML/mrsad_ml /build/ML/mrsad_ml
RUN pip install --no-deps /build/ML \
 && python -c "import mrsad_ml, fastapi, torch, facenet_pytorch, ultralytics, cv2, imageio_ffmpeg; print('imports ok', torch.__version__)"

FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    HOME=/home/mrsad \
    YOLO_CONFIG_DIR=/tmp/ultralytics \
    MPLCONFIGDIR=/tmp/matplotlib \
    YOLO_OFFLINE=1 \
    YOLO_WEIGHTS=/opt/models/yolo11n.pt \
    CLIP_STORAGE_DIR=/data/clips \
    HOST=0.0.0.0 \
    PORT=8000
RUN groupadd --system --gid 10001 mrsad \
 && useradd --system --uid 10001 --gid mrsad --home-dir /home/mrsad --create-home mrsad
COPY --from=deps /opt/venv /opt/venv
COPY --from=weights --chown=root:root /models/checkpoints /home/mrsad/.cache/torch/checkpoints
COPY --from=weights --chown=root:root /models/yolo11n.pt /opt/models/yolo11n.pt
WORKDIR /app
COPY marsad/backend/alembic.ini ./alembic.ini
COPY marsad/backend/alembic ./alembic
COPY marsad/backend/app ./app
COPY --chmod=0755 marsad/infra/docker/mrsad-api/entrypoint.sh /usr/local/bin/mrsad-entrypoint
RUN python -m compileall -q app alembic
EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/mrsad-entrypoint"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host \"${HOST}\" --port \"${PORT}\" --workers 1 --proxy-headers --timeout-graceful-shutdown 20"]
