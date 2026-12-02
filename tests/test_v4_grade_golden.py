"""Serving grade/index must match the training repo's rules (golden file from review-model)."""

import json
from pathlib import Path

from app.analyzers.p_text_v4 import V4Policy, grade, policy_index

GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "v4_grade_golden.json").read_text())


def test_serving_matches_training_rules_on_cut_edges():
    p = GOLDEN["policy"]
    policy = V4Policy(p["version"], p["warn_cut"], p["danger_cut"])
    for case in GOLDEN["cases"]:
        prob = case["probability"]
        assert grade(prob, policy) == case["level"], prob
        assert policy_index(prob, policy) == case["policy_index"], prob
        assert round((1 - prob) * 100) == case["text_score"], prob
