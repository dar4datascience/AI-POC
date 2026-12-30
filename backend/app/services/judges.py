"""Code Judge + Independent LLM Rubric Judge for ExecutiveBrief evaluation.

Implements Sessions 3 & 4 of the Six-Session Agentic Engineering Journey:
- Deterministic Code Judge checks (schema, verdict, URLs, citation overlap, rigor)
- Independent LLM-as-a-Judge rubric via OpenRouter (4 dimensions scored 1-5)
- Unified 6-Dimension Scorecard and release-gate verdict
"""

from __future__ import annotations

import json
import re
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from app.config import get_settings
from app.schemas.brief import ExecutiveBrief
from app.services.openrouter import openrouter_service
from app.tools.research_tools import verify_citations

DEFAULT_JUDGE_MODEL = "anthropic/claude-haiku-5.5"
DEFAULT_PASS_THRESHOLD = 70

DimensionStatus = Literal["pass", "warn", "fail"]


class CodeCheckResult(BaseModel):
    id: str
    label: str
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    detail: str


class LlmDimensionScore(BaseModel):
    dimension: str
    score: int = Field(ge=1, le=5)
    rationale: str


class LlmJudgeResult(BaseModel):
    judge_model: str
    scores: list[LlmDimensionScore] = Field(default_factory=list)
    overall_rationale: str = ""
    average_score: float = 0.0
    error: str | None = None


class DimensionCard(BaseModel):
    id: str
    label: str
    status: DimensionStatus
    score_pct: int = Field(ge=0, le=100)
    summary: str


class EvalScorecard(BaseModel):
    code_checks: list[CodeCheckResult]
    code_score_pct: int = Field(ge=0, le=100)
    llm_judge: LlmJudgeResult | None = None
    dimensions: list[DimensionCard]
    overall_score_pct: int = Field(ge=0, le=100)
    pass_threshold: int = DEFAULT_PASS_THRESHOLD
    passed_release_gate: bool
    remediation_feedback: str = ""


_VERDICT_PATTERN = re.compile(
    r"\b(NO[- ]?GO|GO[- ]?WITH[- ]?CONDITIONS|CONDITIONAL|GO)\b",
    re.IGNORECASE,
)

LLM_JUDGE_SYSTEM_PROMPT = """You are an independent, strict executive-research evaluator.
You will be given a research TOPIC and a candidate EXECUTIVE BRIEF (JSON).
Score the brief objectively on four dimensions from 1 (poor) to 5 (excellent):

1. evidence_grounding: Are claims backed by concrete, verifiable sources and URLs rather than vague generalities?
2. regulatory_technical_accuracy: Are technical protocols, platform certification gates, and regulatory/import constraints stated accurately without wishful thinking or hallucinated shortcuts?
3. quantitative_rigor: Are market sizes, MOQs, landed-cost math, and margin estimates internally consistent and realistic?
4. executive_actionability: Is there a clear GO / CONDITIONAL / NO-GO verdict supported by prioritized, concrete next-step recommendations and honest counterpoints?

Return ONLY a valid JSON object matching this exact schema (no markdown fences):
{
  "scores": [
    {"dimension": "evidence_grounding", "score": 1-5, "rationale": "1 concise sentence"},
    {"dimension": "regulatory_technical_accuracy", "score": 1-5, "rationale": "1 concise sentence"},
    {"dimension": "quantitative_rigor", "score": 1-5, "rationale": "1 concise sentence"},
    {"dimension": "executive_actionability", "score": 1-5, "rationale": "1 concise sentence"}
  ],
  "overall_rationale": "2-sentence synthesis of strengths and the single biggest gap."
}"""


def _is_valid_http_url(url: str) -> bool:
    parsed = urlparse((url or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _status_from_pct(pct: int) -> DimensionStatus:
    if pct >= 75:
        return "pass"
    if pct >= 50:
        return "warn"
    return "fail"


def run_code_judge(
    brief: ExecutiveBrief,
    *,
    required_terms: list[str] | None = None,
    min_sources: int = 3,
    min_findings: int = 3,
) -> tuple[list[CodeCheckResult], int]:
    """Run deterministic code-based checks on an ExecutiveBrief."""
    checks: list[CodeCheckResult] = []
    full_text = " ".join(
        [
            brief.title,
            brief.executive_summary,
            *brief.key_findings,
            *brief.risks_and_counterpoints,
            *brief.recommendations,
        ]
    )

    # 1. Schema completeness
    has_summary = len(brief.executive_summary.strip()) >= 80
    has_findings = len(brief.key_findings) >= min_findings
    has_risks = len(brief.risks_and_counterpoints) >= 2
    has_recs = len(brief.recommendations) >= 2
    schema_parts = sum([has_summary, has_findings, has_risks, has_recs])
    checks.append(
        CodeCheckResult(
            id="schema_completeness",
            label="Schema & Section Completeness",
            passed=schema_parts == 4,
            score=schema_parts / 4.0,
            detail=(
                f"summary={len(brief.executive_summary.strip())}ch, "
                f"findings={len(brief.key_findings)}, "
                f"risks={len(brief.risks_and_counterpoints)}, "
                f"recs={len(brief.recommendations)}"
            ),
        )
    )

    # 2. Explicit GO / CONDITIONAL / NO-GO verdict
    verdict_match = _VERDICT_PATTERN.search(brief.executive_summary) or _VERDICT_PATTERN.search(
        full_text
    )
    checks.append(
        CodeCheckResult(
            id="explicit_verdict",
            label="Explicit GO / CONDITIONAL / NO-GO Verdict",
            passed=verdict_match is not None,
            score=1.0 if verdict_match else 0.0,
            detail=(
                f"Detected verdict token '{verdict_match.group(0)}'"
                if verdict_match
                else "No explicit GO / CONDITIONAL / NO-GO verdict found"
            ),
        )
    )

    # 3. Valid HTTP(S) sources count
    valid_urls = [s.url for s in brief.sources if _is_valid_http_url(s.url)]
    url_ratio = min(1.0, len(valid_urls) / max(1, min_sources))
    checks.append(
        CodeCheckResult(
            id="source_urls",
            label=f"Verified Source URLs (>= {min_sources})",
            passed=len(valid_urls) >= min_sources,
            score=round(url_ratio, 3),
            detail=f"{len(valid_urls)} valid http(s) URLs out of {len(brief.sources)} sources",
        )
    )

    # 4. Deterministic citation overlap between key_findings and sources
    source_blobs = [f"{s.title} {s.url} {s.snippet}" for s in brief.sources]
    if brief.key_findings and source_blobs:
        citation_report = json.loads(verify_citations(brief.key_findings, source_blobs))
        total = max(1, citation_report.get("total_claims", 1))
        supported = citation_report.get("supported", 0)
        weak = citation_report.get("weakly_supported", 0)
        overlap_score = min(1.0, (supported + 0.5 * weak) / total)
        checks.append(
            CodeCheckResult(
                id="citation_overlap",
                label="Finding-to-Source Citation Grounding",
                passed=overlap_score >= 0.4,
                score=round(overlap_score, 3),
                detail=f"supported={supported}, weakly_supported={weak}, total={total}",
            )
        )
    else:
        checks.append(
            CodeCheckResult(
                id="citation_overlap",
                label="Finding-to-Source Citation Grounding",
                passed=False,
                score=0.0,
                detail="Missing key_findings or sources for citation check",
            )
        )

    # 5. Quantitative evidence presence (numbers, currencies, percentages)
    quant_hits = re.findall(r"(?:\$|MXN|USD|%|\b\d+(?:\.\d+)?\s*(?:M|B|k|units|MOQ)\b)", full_text, re.IGNORECASE)
    quant_score = min(1.0, len(quant_hits) / 4.0)
    checks.append(
        CodeCheckResult(
            id="quantitative_signals",
            label="Quantitative & Unit-Economics Signals",
            passed=len(quant_hits) >= 3,
            score=round(quant_score, 3),
            detail=f"{len(quant_hits)} numeric/currency/percentage signals detected",
        )
    )

    # 6. Optional required domain terms check
    terms = [t.strip() for t in (required_terms or []) if t.strip()]
    if terms:
        lower_text = full_text.lower()
        matched = [t for t in terms if t.lower() in lower_text]
        missing = [t for t in terms if t.lower() not in lower_text]
        term_score = len(matched) / len(terms)
        checks.append(
            CodeCheckResult(
                id="required_terms",
                label="Mandatory Domain Coverage",
                passed=len(missing) == 0,
                score=round(term_score, 3),
                detail=(
                    f"Matched all {len(terms)} required terms"
                    if not missing
                    else f"Missing required terms: {', '.join(missing)}"
                ),
            )
        )

    code_score_pct = round(100 * sum(c.score for c in checks) / max(1, len(checks)))
    return checks, code_score_pct


async def run_llm_judge(
    topic: str,
    brief: ExecutiveBrief,
    *,
    judge_model: str = DEFAULT_JUDGE_MODEL,
) -> LlmJudgeResult:
    """Run an independent OpenRouter LLM rubric judge against an ExecutiveBrief."""
    settings = get_settings()
    if not settings.has_api_key():
        return LlmJudgeResult(
            judge_model=judge_model,
            error="OPENROUTER_API_KEY is not configured; skipped LLM judge.",
        )

    client = openrouter_service.create_async_client()
    user_payload = (
        f"TOPIC:\n{topic}\n\n"
        f"CANDIDATE EXECUTIVE BRIEF (JSON):\n{brief.model_dump_json(indent=2)}"
    )
    try:
        resp = await client.chat.completions.create(
            model=judge_model,
            messages=[
                {"role": "system", "content": LLM_JUDGE_SYSTEM_PROMPT},
                {"role": "user", "content": user_payload},
            ],
            temperature=0.0,
            max_tokens=2500,
            response_format={"type": "json_object"},
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL).strip()
        parsed = json.loads(raw)
        scores = [
            LlmDimensionScore(
                dimension=str(item.get("dimension", "unknown")),
                score=max(1, min(5, int(item.get("score", 3)))),
                rationale=str(item.get("rationale", "")),
            )
            for item in parsed.get("scores", [])
        ]
        avg = round(sum(s.score for s in scores) / len(scores), 2) if scores else 0.0
        return LlmJudgeResult(
            judge_model=resp.model or judge_model,
            scores=scores,
            overall_rationale=str(parsed.get("overall_rationale", "")),
            average_score=avg,
        )
    except Exception as exc:  # noqa: BLE001 - return clean judge error
        return LlmJudgeResult(
            judge_model=judge_model,
            error=f"LLM judge call failed: {exc}",
        )


def build_remediation_feedback(
    code_checks: list[CodeCheckResult],
    llm_judge: LlmJudgeResult | None,
) -> str:
    """Produce concise instruction feedback for self-healing retry loops."""
    issues: list[str] = []
    for chk in code_checks:
        if not chk.passed:
            issues.append(f"- Fix [{chk.label}]: {chk.detail}")
    if llm_judge and llm_judge.scores:
        for dim in llm_judge.scores:
            if dim.score <= 3:
                issues.append(f"- Improve [{dim.dimension}] ({dim.score}/5): {dim.rationale}")
    if not issues:
        return "All release-gate checks passed."
    return (
        "Previous draft failed the release gate. Revise the brief to fix these exact issues:\n"
        + "\n".join(issues)
    )


async def evaluate_brief(
    topic: str,
    brief: ExecutiveBrief,
    *,
    use_llm_judge: bool = True,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    required_terms: list[str] | None = None,
    pass_threshold: int = DEFAULT_PASS_THRESHOLD,
) -> EvalScorecard:
    """Combine Code Judge + optional Independent LLM Judge into a 6-Dimension Scorecard."""
    code_checks, code_score_pct = run_code_judge(brief, required_terms=required_terms)
    by_id = {c.id: c for c in code_checks}

    llm_result: LlmJudgeResult | None = None
    if use_llm_judge:
        llm_result = await run_llm_judge(topic, brief, judge_model=judge_model)

    llm_by_dim = (
        {s.dimension: s for s in llm_result.scores}
        if llm_result and llm_result.scores
        else {}
    )

    def _llm_pct(dim_name: str, fallback_pct: int) -> tuple[int, str]:
        if dim_name in llm_by_dim:
            item = llm_by_dim[dim_name]
            return round(item.score * 20), item.rationale
        return fallback_pct, "Code-judge estimate (LLM judge not run)"

    verdict_pct = round(by_id["explicit_verdict"].score * 100)
    citation_pct = round(
        ((by_id["source_urls"].score + by_id["citation_overlap"].score) / 2.0) * 100
    )
    schema_pct = round(by_id["schema_completeness"].score * 100)
    quant_code_pct = round(by_id["quantitative_signals"].score * 100)

    reg_fallback = (
        round(by_id["required_terms"].score * 100)
        if "required_terms" in by_id
        else citation_pct
    )
    reg_pct, reg_summary = _llm_pct("regulatory_technical_accuracy", reg_fallback)
    quant_pct, quant_summary = _llm_pct("quantitative_rigor", quant_code_pct)
    action_pct, action_summary = _llm_pct(
        "executive_actionability",
        round((verdict_pct + schema_pct) / 2),
    )
    evid_pct, evid_summary = _llm_pct("evidence_grounding", citation_pct)
    grounded_pct = round((citation_pct + evid_pct) / 2) if llm_by_dim else citation_pct

    dimensions = [
        DimensionCard(
            id="verdict_coverage",
            label="1. Verdict & Coverage",
            status=_status_from_pct(verdict_pct),
            score_pct=verdict_pct,
            summary=by_id["explicit_verdict"].detail,
        ),
        DimensionCard(
            id="citation_grounding",
            label="2. Citation Grounding",
            status=_status_from_pct(grounded_pct),
            score_pct=grounded_pct,
            summary=evid_summary if llm_by_dim else by_id["source_urls"].detail,
        ),
        DimensionCard(
            id="regulatory_accuracy",
            label="3. Regulatory & Tech Accuracy",
            status=_status_from_pct(reg_pct),
            score_pct=reg_pct,
            summary=reg_summary,
        ),
        DimensionCard(
            id="schema_compliance",
            label="4. Schema Compliance",
            status=_status_from_pct(schema_pct),
            score_pct=schema_pct,
            summary=by_id["schema_completeness"].detail,
        ),
        DimensionCard(
            id="quantitative_rigor",
            label="5. Quantitative Rigor",
            status=_status_from_pct(quant_pct),
            score_pct=quant_pct,
            summary=quant_summary if llm_by_dim else by_id["quantitative_signals"].detail,
        ),
        DimensionCard(
            id="executive_actionability",
            label="6. Executive Actionability",
            status=_status_from_pct(action_pct),
            score_pct=action_pct,
            summary=action_summary,
        ),
    ]

    if llm_result and llm_result.scores:
        llm_pct_avg = round(llm_result.average_score * 20)
        overall_score_pct = round(0.45 * code_score_pct + 0.55 * llm_pct_avg)
    else:
        overall_score_pct = code_score_pct

    passed = overall_score_pct >= pass_threshold and by_id["schema_completeness"].passed
    remediation = "" if passed else build_remediation_feedback(code_checks, llm_result)

    return EvalScorecard(
        code_checks=code_checks,
        code_score_pct=code_score_pct,
        llm_judge=llm_result,
        dimensions=dimensions,
        overall_score_pct=overall_score_pct,
        pass_threshold=pass_threshold,
        passed_release_gate=passed,
        remediation_feedback=remediation,
    )
