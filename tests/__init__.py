"""Test package init.

Runs before conftest imports `atlas.config`, so this is the right place to choose the test
profile. Pick one explicitly:

    ENV_FILE=.env.test-gemini uv run pytest     # whole app on Gemini
    ENV_FILE=.env.test-ollama uv run pytest     # whole app on local Ollama

If ENV_FILE isn't set, default to the gemini profile (then plain `.env.test`, then `.env`).
"""

import os
from pathlib import Path

if "ENV_FILE" not in os.environ:
    for _candidate in (".env.test-gemini", ".env.test"):
        if Path(_candidate).exists():
            os.environ["ENV_FILE"] = _candidate
            break
