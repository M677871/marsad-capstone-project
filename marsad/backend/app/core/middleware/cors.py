"""CORS: the browser origins allowed to call the API come from `.env` (CORS_ORIGINS)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings


def install_cors(app: FastAPI, settings: Settings) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        # Range: the evidence-clip player fetches a clip in byte ranges, with its token in a header
        # rather than in the URL (features/proctoring/clips/routes/clip_routes.py).
        allow_headers=["Authorization", "Content-Type", "Range"],
        # A report export names its file in Content-Disposition, which a browser hides from the
        # UI's cross-origin fetch unless it is exposed. It carries no data beyond the file name.
        # Content-Range tells the clip player the clip's total size, so it knows when it has all.
        expose_headers=["Content-Disposition", "Content-Range"],
    )
