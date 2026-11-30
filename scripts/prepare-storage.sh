#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
PYTHONPATH="$project_dir/backend" .venv/bin/python - <<'PY'

import os

from app.core.config import Settings

settings = Settings()
data = settings.persistent_data_dir.resolve()
logs = settings.log_dir.resolve()
database = settings.sqlite_path
for directory in dict.fromkeys((database.parent, data / "db", data / "photos", data / "processed",
                  data / "backups", logs)):
    directory.mkdir(parents=True, exist_ok=True)
    if not os.access(directory, os.W_OK | os.X_OK):
        raise SystemExit(f"Storage directory is not writable: {directory}")
    print(directory)
PY
