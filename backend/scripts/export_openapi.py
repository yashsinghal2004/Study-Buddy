"""Write the API contract to openapi.json (the frontend generates its types from this file).

Usage:  python scripts/export_openapi.py          # rewrite openapi.json
        python scripts/export_openapi.py --check  # exit 1 if the committed file is stale
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from study_buddy.api.app import create_app
from study_buddy.config import Settings

TARGET = Path(__file__).resolve().parents[1] / "openapi.json"


def build_schema() -> str:
    # Auth enabled so that the credential routes appear in the contract.
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        llm_provider="fake",
        auth_enabled=True,
        jwt_secret="x" * 32,  # type: ignore[arg-type]
    )
    return json.dumps(create_app(settings).openapi(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    schema = build_schema()
    if "--check" in sys.argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != schema:
            print("openapi.json is out of date: run `make openapi`", file=sys.stderr)
            return 1
        return 0
    TARGET.write_text(schema, encoding="utf-8", newline="\n")
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
