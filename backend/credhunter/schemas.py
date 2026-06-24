from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CandidateFinding:
    file: str
    line: int
    rule_id: str
    secret_type: str
    secret_value: str
    entropy: float = 0.0
    start_line: int = 0
    end_line: int = 0


@dataclass
class FinalFinding:
    file: str
    line: int
    secret_type: str
    is_secret: bool
    confidence: float
    severity: str
    explanation: str
    remediation: str
    decision: str
