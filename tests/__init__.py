"""Test package init.

Runs before conftest imports `atlas.config`, so this is the right place to point the
whole test session at the dedicated TESTING instance: if `.env.test` exists, select it as
the env file (the app/runtime still uses `.env`). Override explicitly with
`ENV_FILE=... uv run pytest` if you want a different file.
"""

import os
from pathlib import Path

if Path(".env.test").exists():
    os.environ.setdefault("ENV_FILE", ".env.test")
