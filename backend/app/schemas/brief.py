import json
import re
from typing import Any

from pydantic import BaseModel, Field


class SourceItem(BaseModel):
    title: str
    url: str = ""
    snippet: str = ""


class ExecutiveBrief(BaseModel):
    title: str
    executive_summary: str
    key_findings: list[str]
    risks_and_counterpoints: list[str]
    recommendations: list[str]
    sources: list[SourceItem] = Field(default_factory=list)
    confidence_score: float = Field(default=0.8, ge=0.0, le=1.0)


_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def _coerce_str_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(v) for v in value if v is not None]
    return []


def _parse_sources(value: Any) -> list[SourceItem]:
    sources: list[SourceItem] = []
    if not isinstance(value, list):
        return sources
    for item in value:
        try:
            if isinstance(item, dict):
                sources.append(SourceItem(**item))
            elif item:
                sources.append(SourceItem(title=str(item)))
        except (TypeError, ValueError):
            continue
    return sources


def _parse_confidence(value: Any) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.8
    return min(max(score, 0.0), 1.0)


def _parse_dict(data: dict[str, Any], fallback_title: str) -> ExecutiveBrief:
    title = data.get("title")
    summary = data.get("executive_summary") or data.get("summary") or data.get(
        "executiveSummary"
    )
    return ExecutiveBrief(
        title=str(title).strip() if title else fallback_title,
        executive_summary=str(summary).strip() if summary else "",
        key_findings=_coerce_str_list(data.get("key_findings") or data.get("keyFindings")),
        risks_and_counterpoints=_coerce_str_list(
            data.get("risks_and_counterpoints")
            or data.get("risksAndCounterpoints")
            or data.get("risks")
        ),
        recommendations=_coerce_str_list(data.get("recommendations") or data.get("recommendation")),
        sources=_parse_sources(data.get("sources")),
        confidence_score=_parse_confidence(data.get("confidence_score", 0.8)),
    )


def _parse_json_text(text: str, fallback_title: str) -> ExecutiveBrief | None:
    candidates = [text.strip()]
    match = _FENCED_JSON_RE.search(text)
    if match:
        candidates.insert(0, match.group(1))
    for candidate in candidates:
        candidate = candidate.strip()
        if not (candidate.startswith("{") and candidate.endswith("}")):
            continue
        try:
            return _parse_dict(json.loads(candidate), fallback_title)
        except (json.JSONDecodeError, ValueError, TypeError):
            continue
    return None


def parse_executive_brief(
    raw: str | dict[str, Any] | ExecutiveBrief,
    fallback_title: str = "Executive Brief",
) -> ExecutiveBrief:
    """Normalize an LLM output into an ExecutiveBrief.

    Accepts an ExecutiveBrief, a dict, raw JSON text, markdown ```json
    fenced blocks, and plain prose (wrapped into a summary field).
    """
    if isinstance(raw, ExecutiveBrief):
        return raw
    if isinstance(raw, dict):
        return _parse_dict(raw, fallback_title)
    if not isinstance(raw, str):
        return ExecutiveBrief(
            title=fallback_title,
            executive_summary=str(raw),
            key_findings=[],
            risks_and_counterpoints=[],
            recommendations=[],
        )
    parsed = _parse_json_text(raw, fallback_title)
    if parsed is not None:
        return parsed
    return ExecutiveBrief(
        title=fallback_title,
        executive_summary=raw.strip(),
        key_findings=[],
        risks_and_counterpoints=[],
        recommendations=[],
    )
