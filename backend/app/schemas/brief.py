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


_TEXT_KEYS = (
    "text", "claim", "finding", "findings", "description", "content",
    "detail", "statement", "summary", "item",
)
_URL_KEYS = ("url", "citation_url", "link", "href", "source_url", "uri")
_TITLE_KEYS = ("title", "name", "label", "item", "source", "headline")
_SNIPPET_KEYS = ("snippet", "summary", "description", "excerpt", "text")


def _first_str(data: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _dict_to_text(data: dict[str, Any]) -> str:
    """Best-effort flattening of a structured finding/risk dict to text."""
    text = _first_str(data, _TEXT_KEYS)
    if text:
        return text
    parts = [
        str(v).strip() for v in data.values() if isinstance(v, str) and v.strip()
    ]
    return ". ".join(parts) if parts else json.dumps(data, ensure_ascii=False)


def _coerce_str_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            if item is None:
                continue
            if isinstance(item, str):
                if item.strip():
                    out.append(item.strip())
            elif isinstance(item, dict):
                out.append(_dict_to_text(item))
            else:
                out.append(str(item))
        return out
    return []


def _normalize_url(url: str) -> str:
    """Add a scheme to bare-domain URLs so http(s) validation passes."""
    u = url.strip()
    if re.match(r"^https?://", u, re.IGNORECASE):
        return u
    if u.lower().startswith("www.") or (
        "." in u.split("/")[0] and " " not in u
    ):
        return f"https://{u}"
    return u


def _looks_like_url(text: str) -> bool:
    s = text.strip()
    if re.match(r"^(https?://|www\.)", s, re.IGNORECASE):
        return True
    # bare domain/path with no spaces (e.g. "example.com/path")
    return len(s) > 4 and " " not in s and "." in s.split("/")[0]


def _parse_sources(value: Any) -> list[SourceItem]:
    sources: list[SourceItem] = []
    if not isinstance(value, list):
        return sources
    for item in value:
        try:
            if isinstance(item, dict):
                url = _first_str(item, _URL_KEYS)
                title = _first_str(item, _TITLE_KEYS) or _dict_to_text(item)
                snippet = _first_str(item, _SNIPPET_KEYS)
                if url:
                    sources.append(
                        SourceItem(
                            title=title or url,
                            url=_normalize_url(url),
                            snippet=snippet,
                        )
                    )
                elif title:
                    sources.append(SourceItem(title=title, snippet=snippet))
            elif isinstance(item, str) and item.strip():
                s = item.strip()
                if _looks_like_url(s):
                    sources.append(
                        SourceItem(title=s, url=_normalize_url(s))
                    )
                else:
                    sources.append(SourceItem(title=s))
        except (TypeError, ValueError):
            continue
    return sources


def _parse_confidence(value: Any) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.8
    return min(max(score, 0.0), 1.0)


_VERDICT_FIELD_KEYS = ("verdict", "explicit_verdict", "overall_verdict", "decision")
_VERDICT_TOKEN_RE = re.compile(
    r"\b(NO[- ]?GO|GO[- ]?WITH[- ]?CONDITIONS|CONDITIONAL|GO)\b", re.IGNORECASE
)


def _parse_dict(data: dict[str, Any], fallback_title: str) -> ExecutiveBrief:
    title = data.get("title")
    summary = data.get("executive_summary") or data.get("summary") or data.get(
        "executiveSummary"
    )
    summary_text = str(summary).strip() if summary else ""
    # LLMs sometimes emit the verdict as a top-level field outside the schema;
    # fold it into the summary so downstream judges can see it.
    verdict = _first_str(data, _VERDICT_FIELD_KEYS)
    if verdict and not _VERDICT_TOKEN_RE.search(summary_text):
        summary_text = f"Verdict: {verdict}\n\n{summary_text}".strip()
    return ExecutiveBrief(
        title=str(title).strip() if title else fallback_title,
        executive_summary=summary_text,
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
