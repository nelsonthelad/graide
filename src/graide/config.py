"""Paths, grade classes and PSA's published limits shared across GrAIde."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("GRAIDE_DATA", REPO_ROOT / "data"))
MANIFEST_PATH = DATA_DIR / "manifests" / "cards.csv"

# Same keys and order as the demo app (graide.app.grading.GRADE_CLASSES).
GRADE_CLASSES = ("6_or_below", "7", "8", "9", "10")

# PSA's centering limits: (grade, max front %, max back %). "55" means the
# larger border is at most 55% of the two opposite borders. Grades 9 to 6 come
# from collector summaries of https://www.psacard.com/resources/cardgradingstandards.
CENTERING_LIMITS = (
    (10, 55.0, 75.0),
    (9, 60.0, 90.0),
    (8, 65.0, 90.0),
    (7, 70.0, 90.0),
    (6, 80.0, 90.0),
)


def grade_to_class(grade) -> str | None:
    """Map a PSA grade (1 to 10, half grades allowed) to one of GRADE_CLASSES."""
    if grade is None or str(grade).strip() == "":
        return None
    value = float(grade)
    if value >= 10:
        return "10"
    if value >= 9:
        return "9"
    if value >= 8:
        return "8"
    if value >= 7:
        return "7"
    return "6_or_below"


def load_env_file(path: Path = REPO_ROOT / ".env") -> None:
    """Read KEY=value lines from .env into os.environ (existing values win)."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def use_system_certificates() -> None:
    """Verify HTTPS with the operating system's certificate store when possible.

    On Windows, Python's own certificate list often lacks the root that
    antivirus HTTPS scanning or a campus network installs, which shows up as
    CERTIFICATE_VERIFY_FAILED. The optional `truststore` package
    (pip install truststore) makes Python use the Windows/macOS store instead.
    """
    try:
        import truststore
    except ImportError:
        return
    truststore.inject_into_ssl()
