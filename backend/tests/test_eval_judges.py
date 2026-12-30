"""Tests for the Code Judge + independent LLM rubric (app.services.judges)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.brief import ExecutiveBrief, SourceItem
from app.services import judges
from app.services.judges import (
    build_remediation_feedback,
    evaluate_brief,
    run_code_judge,
)

client = TestClient(app)

TOPIC = "Feasibility of BLE trackers for cyclists in Mexico"

STRONG_BRIEF = ExecutiveBrief(
    title="BLE Tracker Feasibility for Mexican Cyclists",
    executive_summary=(
        "CONDITIONAL GO: dual-protocol BLE trackers are viable for cyclists "
        "in Mexico only through a certified Find Hub network or a proprietary "
        "companion app. Apple Find My requires MFi certification at roughly "
        "$1,500 plus per-unit licensing, while Google Find Hub certification "
        "is cheaper but mandatory — uncertified Eddystone/iBeacon hardware "
        "cannot join either crowdsourced network. Landed unit cost is "
        "estimated at MXN 1,200–1,800 after 16% IVA and ~8% import duties, "
        "supporting a retail price near MXN 2,500 with 45% gross margin."
    ),
    key_findings=[
        (
            "Apple Find My accessory certification requires MFi membership and "
            "Find My specification compliance before devices can appear in the "
            "Apple ecosystem."
        ),
        (
            "Google Find Hub certification has a lower barrier and Android holds "
            "roughly 75% smartphone share across Mexico."
        ),
        (
            "Eddystone beacon support was deprecated by Google, leaving iBeacon "
            "and proprietary GATT profiles as the practical BLE options."
        ),
    ],
    risks_and_counterpoints=[
        (
            "IFT homologación and NOM-019 electrical safety certification add "
            "roughly 8–12 weeks and MXN 40,000 to launch cost."
        ),
        (
            "China white-label BOM at $6–$9 per unit leaves thin margin if "
            "certification costs are amortized over low volumes."
        ),
    ],
    recommendations=[
        (
            "Pursue Google Find Hub certification first given Mexico's Android "
            "majority, then evaluate Apple MFi as a phase-two expansion."
        ),
        (
            "Prototype with a certified single-network module and validate "
            "detection rates across CDMX, Guadalajara, and Monterrey."
        ),
    ],
    sources=[
        SourceItem(
            title="Apple Find My accessory program and MFi requirements",
            url="https://mfi.apple.com/accessory-find-my",
            snippet="Find My accessories require MFi certification and "
            "specification compliance for the Apple ecosystem.",
        ),
        SourceItem(
            title="Google Find Hub accessory certification overview",
            url="https://developers.google.com/find-hub",
            snippet="Google Find Hub certification enables accessories to "
            "join the Android crowdsourced device-finding network.",
        ),
        SourceItem(
            title="Eddystone beacon specification deprecation notice",
            url="https://github.com/google/eddystone",
            snippet="Google deprecated Eddystone beacon support; iBeacon and "
            "proprietary profiles remain the practical options.",
        ),
        SourceItem(
            title="Mexico import tariff schedule for electronic devices",
            url="https://www.gob.mx/se",
            snippet="Import duties of roughly 8% plus 16% IVA apply to "
            "imported electronic tracking devices.",
        ),
    ],
    confidence_score=0.82,
)

WEAK_BRIEF = ExecutiveBrief(
    title="BLE trackers",
    executive_summary="Maybe a good idea for cyclists.",
    key_findings=["People lose bikes sometimes."],
    risks_and_counterpoints=["Could be hard."],
    recommendations=["Try it."],
    sources=[
        SourceItem(title="Random page", url="not-a-valid-url", snippet="x"),
    ],
    confidence_score=0.3,
)


def test_run_code_judge_strong_brief_passes():
    checks, score = run_code_judge(STRONG_BRIEF, required_terms=["MFi", "IVA"])
    by_id = {c.id: c for c in checks}
    assert score >= 70
    assert by_id["schema_completeness"].passed
    assert by_id["explicit_verdict"].passed
    assert by_id["source_urls"].passed
    assert by_id["citation_overlap"].passed
    assert by_id["quantitative_signals"].passed
    assert by_id["required_terms"].passed


def test_run_code_judge_weak_brief_fails_and_feedback():
    checks, score = run_code_judge(
        WEAK_BRIEF, required_terms=["MFi", "Find Hub", "IFT"]
    )
    by_id = {c.id: c for c in checks}
    assert score < 70
    assert not by_id["schema_completeness"].passed
    assert not by_id["explicit_verdict"].passed
    assert not by_id["source_urls"].passed
    assert not by_id["required_terms"].passed

    feedback = build_remediation_feedback(checks, None)
    assert "release gate" in feedback.lower()
    assert "MFi" in feedback or "Find Hub" in feedback or "IFT" in feedback


@pytest.mark.asyncio
async def test_evaluate_brief_without_llm_judge():
    scorecard = await evaluate_brief(
        TOPIC, STRONG_BRIEF, use_llm_judge=False, pass_threshold=70
    )
    assert scorecard.llm_judge is None
    assert len(scorecard.dimensions) == 6
    assert {d.id for d in scorecard.dimensions} == {
        "verdict_coverage",
        "citation_grounding",
        "regulatory_accuracy",
        "schema_compliance",
        "quantitative_rigor",
        "executive_actionability",
    }
    assert scorecard.overall_score_pct == scorecard.code_score_pct
    assert scorecard.passed_release_gate is True
    assert scorecard.remediation_feedback == ""


@pytest.mark.asyncio
async def test_evaluate_brief_with_mocked_llm_judge(monkeypatch):
    async def fake_llm_judge(topic, brief, *, judge_model):
        return judges.LlmJudgeResult(
            judge_model=judge_model,
            scores=[
                judges.LlmDimensionScore(
                    dimension="evidence_grounding", score=5, rationale="Strong."
                ),
                judges.LlmDimensionScore(
                    dimension="regulatory_technical_accuracy",
                    score=4,
                    rationale="Mostly accurate.",
                ),
                judges.LlmDimensionScore(
                    dimension="quantitative_rigor", score=4, rationale="OK math."
                ),
                judges.LlmDimensionScore(
                    dimension="executive_actionability",
                    score=5,
                    rationale="Clear verdict + steps.",
                ),
            ],
            overall_rationale="Well grounded brief.",
            average_score=4.5,
        )

    monkeypatch.setattr(judges, "run_llm_judge", fake_llm_judge)
    scorecard = await evaluate_brief(
        TOPIC, STRONG_BRIEF, use_llm_judge=True, judge_model="test/judge"
    )
    assert scorecard.llm_judge is not None
    assert scorecard.llm_judge.average_score == 4.5
    assert len(scorecard.dimensions) == 6
    # Weighted blend: 0.45 * code + 0.55 * (avg*20)
    expected = round(
        0.45 * scorecard.code_score_pct + 0.55 * round(4.5 * 20)
    )
    assert scorecard.overall_score_pct == expected


@pytest.mark.asyncio
async def test_evaluate_brief_weak_fails_gate_with_remediation():
    scorecard = await evaluate_brief(
        TOPIC,
        WEAK_BRIEF,
        use_llm_judge=False,
        required_terms=["MFi", "IFT"],
        pass_threshold=70,
    )
    assert scorecard.passed_release_gate is False
    assert scorecard.remediation_feedback


def test_eval_judge_endpoint_without_llm():
    resp = client.post(
        "/api/eval/judge",
        json={
            "topic": TOPIC,
            "brief": STRONG_BRIEF.model_dump(),
            "use_llm_judge": False,
            "pass_threshold": 70,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["code_score_pct"] >= 70
    assert body["passed_release_gate"] is True
    assert len(body["dimensions"]) == 6
    assert len(body["code_checks"]) >= 5
    assert body["llm_judge"] is None
