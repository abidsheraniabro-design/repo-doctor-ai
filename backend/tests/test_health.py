from __future__ import annotations

from repo_doctor.health_score_engine import WEIGHTS, compute_health, grade_for


def _section(score=80):
    return {"score": score, "summary": "summary", "issues": []}


def test_weights_sum_to_one_hundred():
    assert sum(WEIGHTS.values()) == 100


def test_weighted_score_is_computed_from_categories():
    health = compute_health(
        structure=_section(80),
        security=_section(40),
        quality={**_section(70), "maintainability_score": 90},
        dependencies=_section(100),
        documentation=_section(60),
        testing=_section(50),
        cicd=_section(80),
        issues=[],
    )
    expected = round(
        40 * 24 / 100 + 70 * 18 / 100 + 60 * 14 / 100 + 50 * 14 / 100
        + 100 * 10 / 100 + 80 * 8 / 100 + 80 * 7 / 100 + 90 * 5 / 100
    )
    assert health["overall"] == expected
    assert health["grade"] == grade_for(expected)[0]
    assert len(health["categories"]) == 8


def test_grade_thresholds():
    assert grade_for(95)[0] == "A"
    assert grade_for(85)[0] == "B"
    assert grade_for(75)[0] == "C"
    assert grade_for(65)[0] == "D"
    assert grade_for(10)[0] == "F"
