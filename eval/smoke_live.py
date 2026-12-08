"""Live end-to-end smoke test: run the 5 synthetic agreements through /analyze with real LLM."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.ingest.build_index import PROJECT_ROOT


FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures" / "agreements"


def run_smoke_live(
    *,
    language: str = "en",
    fixtures_dir: Path | str = FIXTURES_DIR,
    results_dir: Path | str = Path("eval/results"),
) -> dict[str, Any]:
    """Run the 5 synthetic anonymised agreements through POST /analyze using the real LLM."""
    load_dotenv()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key or api_key == "your_api_key_here":
        raise RuntimeError(
            "Real LLM_API_KEY is not configured in .env. Set LLM_API_KEY before running eval/smoke_live.py."
        )

    f_dir = Path(fixtures_dir)
    ag_files = sorted(f_dir.glob("*.txt"))
    if len(ag_files) < 5:
        raise FileNotFoundError(
            f"Expected at least 5 synthetic agreement fixtures in {f_dir}, found {len(ag_files)}."
        )

    app = create_app(rate_limit_requests=0)
    client = TestClient(app)

    outputs: list[dict[str, Any]] = []
    for ag_path in ag_files:
        raw_bytes = ag_path.read_bytes()
        resp = client.post(
            "/analyze",
            files={"file": (ag_path.name, raw_bytes, "text/plain")},
            data={"language": language},
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"/analyze failed for {ag_path.name} with status {resp.status_code}: {resp.text}"
            )
        payload = resp.json()
        outputs.append({"agreement_file": ag_path.name, "response": payload})

    report = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "llm_provider": os.getenv("LLM_PROVIDER", "openai"),
        "llm_model": os.getenv("LLM_MODEL", "gpt-4o-mini"),
        "language": language,
        "agreements_count": len(outputs),
        "agreements": outputs,
    }

    out_dir = Path(results_dir)
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"smoke_live_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out_file.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["saved_to"] = str(out_file)
    return report


def main() -> None:
    try:
        report = run_smoke_live()
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        sys.exit(1)

    print(
        f"Ran {report['agreements_count']} synthetic agreements with {report['llm_model']}. "
        f"Saved full outputs to {report['saved_to']}"
    )


if __name__ == "__main__":
    main()
