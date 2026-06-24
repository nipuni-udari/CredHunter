import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from credhunter.gitleaks_runner import _load_json_report, _parse_finding, run_gitleaks

FIXTURES_DIR = Path(__file__).parent / "fixtures"


# --- _parse_finding tests ---

def test_parse_finding_maps_fields():
    raw = {
        "File": "config.py",
        "StartLine": 12,
        "EndLine": 12,
        "RuleID": "generic-api-key",
        "Description": "Generic API Key",
        "Secret": "AKIAIOSFODNN7EXAMPLE",
        "Entropy": 3.84,
    }
    finding = _parse_finding(raw)

    assert finding.file == "config.py"
    assert finding.line == 12
    assert finding.start_line == 12
    assert finding.end_line == 12
    assert finding.rule_id == "generic-api-key"
    assert finding.secret_type == "Generic API Key"
    assert finding.secret_value == "AKIAIOSFODNN7EXAMPLE"
    assert finding.entropy == 3.84


def test_parse_finding_missing_fields_use_defaults():
    finding = _parse_finding({})

    assert finding.file == ""
    assert finding.line == 0
    assert finding.rule_id == ""
    assert finding.entropy == 0.0


# --- _load_json_report tests ---

def test_load_json_report_reads_fixture():
    findings = _load_json_report(str(FIXTURES_DIR / "gitleaks_sample.json"))

    assert len(findings) == 2
    assert findings[0].file == "config.py"
    assert findings[0].rule_id == "generic-api-key"
    assert findings[1].file == "settings.py"
    assert findings[1].rule_id == "aws-access-token"


def test_load_json_report_empty_array(tmp_path):
    report = tmp_path / "report.json"
    report.write_text("[]")

    findings = _load_json_report(str(report))
    assert findings == []


def test_load_json_report_missing_file():
    findings = _load_json_report("/nonexistent/path/report.json")
    assert findings == []


# --- run_gitleaks tests ---

def _fake_gitleaks(report_content: str):
    """Returns a fake _invoke_gitleaks that writes report_content to the report file."""
    def fake_run(repo_path, report_path):
        Path(report_path).write_text(report_content)
        return MagicMock(returncode=0, stderr="")
    return fake_run


def test_run_gitleaks_returns_findings(tmp_path):
    sample = (FIXTURES_DIR / "gitleaks_sample.json").read_text()

    with patch("credhunter.gitleaks_runner._invoke_gitleaks", side_effect=_fake_gitleaks(sample)):
        findings = run_gitleaks(str(tmp_path))

    assert len(findings) == 2


def test_run_gitleaks_no_findings(tmp_path):
    with patch("credhunter.gitleaks_runner._invoke_gitleaks", side_effect=_fake_gitleaks("[]")):
        findings = run_gitleaks(str(tmp_path))

    assert findings == []


def test_run_gitleaks_filters_by_source_files(tmp_path):
    sample = (FIXTURES_DIR / "gitleaks_sample.json").read_text()

    with patch("credhunter.gitleaks_runner._invoke_gitleaks", side_effect=_fake_gitleaks(sample)):
        findings = run_gitleaks(str(tmp_path), source_files=["config.py"])

    assert len(findings) == 1
    assert findings[0].file == "config.py"


def test_run_gitleaks_raises_on_gitleaks_error(tmp_path):
    def fake_error(repo_path, report_path):
        return MagicMock(returncode=2, stderr="fatal: not a valid repo")

    with patch("credhunter.gitleaks_runner._invoke_gitleaks", side_effect=fake_error):
        with pytest.raises(RuntimeError, match="GitLeaks error"):
            run_gitleaks(str(tmp_path))


def test_run_gitleaks_raises_when_not_installed(tmp_path):
    with patch("credhunter.gitleaks_runner._invoke_gitleaks", side_effect=FileNotFoundError):
        with pytest.raises(RuntimeError, match="GitLeaks not found"):
            run_gitleaks(str(tmp_path))
