import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSESSOR = ROOT.parents[3] / "skills" / "spec-driven-development" / "02-assessment" / "sdd-02-assess-implementation-spec"
sys.path.insert(0, str(ASSESSOR))
from scripts.validate_assessment import canonical_report_hash, validate_gate_report

SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")


def test_skill_sample_report_validates_once_placeholders_are_filled():
    report = json.loads(re.search(r"```json\n(.*?)\n```", SKILL, re.S).group(1))
    report["input_hash"] = "a" * 64
    for item in report["evidence"]:
        item["sha256"] = "b" * 64
    report["report_hash"] = canonical_report_hash(report)
    workflow = {
        "workflow_id": report["workflow_id"],
        "release_in_scope": True,
        "requirement_map": report["requirement_links"],
        "gate_state_map": {
            "INDEPENDENT_VERIFICATION": {"status": "PASS", "input_hash": "a" * 64},
            "RELEASE_READINESS": {"status": "PASS", "input_hash": "a" * 64},
        },
        "checkpoints": [{"task_id": "T-01", "state": "COMPLETE", "artifact_hashes": ["a" * 64]}],
    }
    assert validate_gate_report(report, workflow) == []
