"""Zero-key research tools shared across agent frameworks.

All functions are synchronous, return strings, and handle errors
defensively so a single tool failure never crashes an agent run.
"""

import ast
import ipaddress
import json
import operator
import re
import socket
import time
from urllib.parse import quote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

_USER_AGENT = "AI-POC-ResearchBot/0.1"
_HTTP_TIMEOUT = 8.0
_MAX_FETCH_BYTES = 512 * 1024
_MAX_REDIRECTS = 3
_SEARCH_CACHE_TTL = 300.0

_search_cache: dict[tuple[str, int], tuple[float, str]] = {}


# ---------------------------------------------------------------------------
# web_search
# ---------------------------------------------------------------------------


def web_search_results(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """Search the web via DuckDuckGo and return structured results.

    Results are cached in memory for 5 minutes so parallel runs do not
    hit DuckDuckGo rate limits.
    """
    key = (query.lower().strip(), max_results)
    now = time.monotonic()
    cached = _search_cache.get(key)
    if cached is not None and now - cached[0] < _SEARCH_CACHE_TTL:
        return cached[1]

    try:
        raw = DDGS().text(query, max_results=max_results)
    except Exception:  # noqa: BLE001 - tool must never raise
        return []

    results = [
        {
            "title": str(item.get("title", "")),
            "url": str(item.get("href", "")),
            "snippet": str(item.get("body", "")),
        }
        for item in raw
    ]
    _search_cache[key] = (now, results)
    return results


def web_search(query: str, max_results: int = 5) -> str:
    """Search the web via DuckDuckGo and return formatted results."""
    results = web_search_results(query, max_results)
    if not results:
        return f"No results found for: {query}"
    blocks = []
    for i, item in enumerate(results, start=1):
        blocks.append(
            f"{i}. {item['title']}\n   URL: {item['url']}\n   {item['snippet']}"
        )
    return "\n\n".join(blocks)


# ---------------------------------------------------------------------------
# wikipedia_lookup
# ---------------------------------------------------------------------------


def wikipedia_lookup(topic: str) -> str:
    """Look up a topic on English Wikipedia and return its summary."""
    topic = topic.strip()
    if not topic:
        return "Error: topic must not be empty."

    headers = {"User-Agent": _USER_AGENT}
    try:
        with httpx.Client(
            timeout=_HTTP_TIMEOUT, headers=headers, follow_redirects=True
        ) as client:
            search = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "opensearch",
                    "search": topic,
                    "limit": 1,
                    "namespace": 0,
                    "format": "json",
                },
            )
            search.raise_for_status()
            payload = search.json()
            titles = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
            if not titles:
                return f"No Wikipedia article found for: {topic}"
            title = titles[0]

            summary = client.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title)}"
            )
            summary.raise_for_status()
            data = summary.json()
    except Exception as exc:  # noqa: BLE001 - tool must never raise
        return f"Wikipedia lookup failed: {exc}"

    extract = data.get("extract", "")
    page_url = (
        data.get("content_urls", {}).get("desktop", {}).get("page", "")
        or data.get("content_urls", {}).get("mobile", {}).get("page", "")
    )
    return f"Title: {data.get('title', title)}\nURL: {page_url}\n\n{extract}"


# ---------------------------------------------------------------------------
# fetch_url_excerpt (SSRF-safe)
# ---------------------------------------------------------------------------


def _resolve_host_ips(hostname: str) -> list[str]:
    infos = socket.getaddrinfo(hostname, None)
    return sorted({info[4][0].split("%", 1)[0] for info in infos})


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
        or not ip.is_global
    )


def _validate_fetch_url(url: str) -> str | None:
    """Return an error message if the URL is unsafe to fetch, else None."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return f"unsupported scheme '{parsed.scheme or '(none)'}'"
    hostname = parsed.hostname
    if not hostname:
        return "URL has no hostname"

    try:
        ipaddress.ip_address(hostname)
        ips = [hostname]
    except ValueError:
        try:
            ips = _resolve_host_ips(hostname)
        except socket.gaierror:
            return f"could not resolve hostname '{hostname}'"
    if not ips:
        return f"could not resolve hostname '{hostname}'"

    for ip in ips:
        if _is_blocked_ip(ip):
            return f"blocked non-public address {ip}"
    return None


def fetch_url_excerpt(url: str, max_chars: int = 2500) -> str:
    """Fetch a web page and return a cleaned text excerpt.

    SSRF-safe: only http/https, every resolved IP must be globally
    routable, and redirects are re-validated (max 3 hops).
    """
    current = url.strip()
    if not current:
        return "Error: url must not be empty."

    body: bytes | None = None
    content_type = ""
    try:
        with httpx.Client(
            timeout=_HTTP_TIMEOUT,
            headers={"User-Agent": _USER_AGENT},
            follow_redirects=False,
        ) as client:
            for _ in range(_MAX_REDIRECTS + 1):
                error = _validate_fetch_url(current)
                if error:
                    return f"URL blocked: {error}"
                try:
                    with client.stream("GET", current) as resp:
                        location = resp.headers.get("location")
                        if resp.is_redirect and location:
                            current = urljoin(current, location)
                            continue
                        resp.raise_for_status()
                        content_type = resp.headers.get("content-type", "")
                        chunks = []
                        total = 0
                        for chunk in resp.iter_bytes():
                            chunks.append(chunk)
                            total += len(chunk)
                            if total >= _MAX_FETCH_BYTES:
                                break
                        body = b"".join(chunks)
                        charset = resp.charset_encoding or "utf-8"
                except httpx.HTTPError as exc:
                    return f"Fetch failed: {exc}"
                break
            else:
                return "Fetch failed: too many redirects."
    except httpx.HTTPError as exc:
        return f"Fetch failed: {exc}"

    if body is None:
        return "Fetch failed: empty response."

    ctype = content_type.lower()
    if ctype and not any(
        marker in ctype for marker in ("text", "html", "xml", "json", "markdown")
    ):
        return f"Unsupported content type: {content_type}"

    try:
        html = body.decode(charset, errors="replace")
    except (LookupError, UnicodeDecodeError):
        html = body.decode("utf-8", errors="replace")

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    excerpt = soup.get_text(separator=" ", strip=True)
    excerpt = re.sub(r"\s+", " ", excerpt).strip()
    if len(excerpt) > max_chars:
        excerpt = excerpt[:max_chars].rstrip() + "..."

    header = f"URL: {current}"
    if title:
        header += f"\nTitle: {title}"
    return f"{header}\n\n{excerpt}"


# ---------------------------------------------------------------------------
# verify_citations
# ---------------------------------------------------------------------------

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was",
    "were", "for", "on", "with", "as", "at", "by", "that", "this", "it",
    "its", "be", "been", "from", "has", "have", "had", "not", "but", "they",
    "their", "we", "our", "you", "your", "can", "will", "would", "about",
    "into", "over", "after", "than", "then", "them", "these", "those",
    "also", "such", "more", "most", "other", "some", "any", "each", "which",
    "who", "whom", "what", "when", "where", "why", "how", "all", "both",
    "few", "many", "much", "no", "nor", "only", "own", "same", "so", "too",
    "very", "just",
}


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def verify_citations(claims: list[str], sources: list[str]) -> str:
    """Check keyword overlap between claims and source texts.

    Deterministic heuristic: a claim is 'supported' when at least 50% of
    its keywords appear in a single source, 'weakly_supported' at >= 20%,
    otherwise 'unsupported'. Returns a JSON summary.
    """
    if not claims:
        return json.dumps({"error": "no claims provided"}, indent=2)

    source_keywords = [_keywords(s) for s in sources]
    details = []
    supported = weakly_supported = unsupported = 0

    for claim in claims:
        claim_keywords = _keywords(claim)
        best_overlap = 0.0
        best_index: int | None = None
        if claim_keywords:
            for i, sk in enumerate(source_keywords):
                if not sk:
                    continue
                overlap = len(claim_keywords & sk) / len(claim_keywords)
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_index = i

        if best_overlap >= 0.5:
            status = "supported"
            supported += 1
        elif best_overlap >= 0.2:
            status = "weakly_supported"
            weakly_supported += 1
        else:
            status = "unsupported"
            unsupported += 1

        details.append(
            {
                "claim": claim,
                "status": status,
                "best_source_index": best_index,
                "overlap": round(best_overlap, 3),
            }
        )

    return json.dumps(
        {
            "total_claims": len(claims),
            "supported": supported,
            "weakly_supported": weakly_supported,
            "unsupported": unsupported,
            "claims": details,
        },
        indent=2,
    )


# ---------------------------------------------------------------------------
# calculate_metrics
# ---------------------------------------------------------------------------

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {"abs": abs, "round": round, "min": min, "max": max}
_MAX_POW_EXPONENT = 1000


def _eval_node(node: ast.AST):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise TypeError("only numeric literals are allowed")
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > _MAX_POW_EXPONENT:
            raise ValueError("exponent too large")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCS:
            raise ValueError(f"unsupported function '{ast.unparse(node.func)}'")
        if node.keywords:
            raise ValueError("keyword arguments are not allowed")
        args = [_eval_node(arg) for arg in node.args]
        return _FUNCS[node.func.id](*args)
    raise ValueError(f"unsupported expression element: {type(node).__name__}")


def calculate_metrics(expression: str) -> str:
    """Safely evaluate an arithmetic expression.

    Supports +, -, *, /, **, %, unary +/-, and abs/round/min/max.
    Uses AST parsing only - never eval().
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _eval_node(tree)
    except Exception as exc:  # noqa: BLE001 - tool must never raise
        return f"Error evaluating expression: {exc}"
    if isinstance(result, float) and result.is_integer():
        result = int(result)
    return str(result)
