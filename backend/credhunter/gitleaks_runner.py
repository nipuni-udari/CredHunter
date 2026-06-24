import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

from credhunter.schemas import CandidateFinding


def run_gitleaks(repo_path: str, source_files: Optional[List[str]] = None) -> List[CandidateFinding]:
    """Run GitLeaks on repo_path and return a list of candidate findings.

    source_files: if provided, only return findings whose file is in this list.
    """
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".json")
    os.close(tmp_fd)

    try:
        result = _invoke_gitleaks(repo_path, tmp_path)

        if result.returncode != 0:
            raise RuntimeError(f"GitLeaks error: {result.stderr.strip()}")

        findings = _load_json_report(tmp_path)
    except FileNotFoundError:
        raise RuntimeError("GitLeaks not found. Install it and make sure it is on PATH.")
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    if source_files is not None:
        findings = [f for f in findings if f.file in source_files]

    return findings


def _invoke_gitleaks(repo_path: str, report_path: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "gitleaks", "detect",
            "--source", repo_path,
            "--report-format", "json",
            "--report-path", report_path,
            "--no-git",
            "--exit-code", "0",
        ],
        capture_output=True,
        text=True,
    )


def _load_json_report(path: str) -> List[CandidateFinding]:
    try:
        with open(path) as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

    if not data:
        return []

    return [_parse_finding(item) for item in data]


def _parse_finding(raw: dict) -> CandidateFinding:
    return CandidateFinding(
        file=raw.get("File", ""),
        line=raw.get("StartLine", 0),
        rule_id=raw.get("RuleID", ""),
        secret_type=raw.get("Description", ""),
        secret_value=raw.get("Secret", ""),
        entropy=float(raw.get("Entropy", 0.0)),
        start_line=raw.get("StartLine", 0),
        end_line=raw.get("EndLine", 0),
    )
