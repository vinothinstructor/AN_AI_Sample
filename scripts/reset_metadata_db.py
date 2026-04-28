#!/usr/bin/env python3
"""DEV-ONLY: Drop and recreate the metadata DB schema using Alembic.

Never run this against staging or production.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import get_settings


def main() -> int:
    settings = get_settings()

    if settings.environment not in ("local", "dev"):
        print(f"[ABORT] reset_metadata_db is only allowed in local/dev. Got: {settings.environment}")
        return 1

    if not settings.metadata_db_url:
        print("[ABORT] ANALYTICS_AI_METADATA_DB_URL is not set.")
        return 1

    repo_root = Path(__file__).parent.parent
    env = {**os.environ, "ANALYTICS_AI_METADATA_DB_URL": settings.metadata_db_url}

    print(">>> alembic downgrade base")
    r = subprocess.run(
        ["uv", "run", "alembic", "downgrade", "base"],
        cwd=repo_root,
        env=env,
    )
    if r.returncode != 0:
        print("[WARN] downgrade base failed — continuing to upgrade anyway")

    print(">>> alembic upgrade head")
    r = subprocess.run(
        ["uv", "run", "alembic", "upgrade", "head"],
        cwd=repo_root,
        env=env,
    )
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
