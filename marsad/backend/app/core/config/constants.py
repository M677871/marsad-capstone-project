"""Configuration constants that do not depend on the environment."""

from pathlib import Path

MIN_SECRET_LENGTH = 32
#: marsad/backend — what relative paths in settings are resolved against.
BACKEND_DIR = Path(__file__).resolve().parents[3]

# Local-development defaults, used only when the variable is not set (marsad/backend/.env sets
# both). The only URLs written in the backend's code: see docs/CONFIGURATION.md.
DEFAULT_SIS_BASE_URL = "http://localhost:4000"
DEFAULT_CORS_ORIGINS = ["http://localhost:5174"]
