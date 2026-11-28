# merger.py


# ─────────────────────────────────────────
# Deduplicate results
# ─────────────────────────────────────────

def deduplicate(results: list[dict]) -> list[dict]:
    """
    Remove duplicate pages by URL.
    Keeps the one with highest confidence score.
    """
    seen    = {}

    for r in results:
        url  = r.get("url", "")
        conf = r.get("confidence", 0.0)

        if url not in seen:
            seen[url] = r
        else:
            # Keep higher confidence version
            if conf > seen[url].get("confidence", 0.0):
                seen[url] = r

    unique = list(seen.values())
    print(f"   Deduplicated: {len(results)} → {len(unique)} results")
    return unique


# ─────────────────────────────────────────
# Sort results by confidence
# ─────────────────────────────────────────

def sort_by_confidence(results: list[dict]) -> list[dict]:
    """
    Sort results highest confidence first.
    Most relevant content goes to LLM first.
    """
    return sorted(
        results,
        key=lambda x: x.get("confidence", 0.0),
        reverse=True
    )


# ─────────────────────────────────────────
# Filter weak results
# ─────────────────────────────────────────

def filter_weak(results: list[dict], threshold: float = 0.30) -> list[dict]:
    """
    Remove results below confidence threshold.
    Dead streams may have passed empty content.
    """
    strong = [r for r in results if r.get("confidence", 0.0) >= threshold]
    print(f"   Filtered weak: {len(results)} → {len(strong)} results")
    return strong


# ─────────────────────────────────────────
# Trim content to avoid token overflow
# ─────────────────────────────────────────

def trim_content(results: list[dict], max_chars_per_page: int = 5000) -> list[dict]:
    """
    Trim each page's content to max_chars_per_page.
    Prevents token overflow when feeding to LLM conciser.
    """
    trimmed = []
    for r in results:
        content = r.get("content", "")
        if len(content) > max_chars_per_page:
            content = content[:max_chars_per_page] + "..."
        trimmed.append({**r, "content": content})
    return trimmed


# ─────────────────────────────────────────
# Format for LLM
# ─────────────────────────────────────────

def format_for_llm(results: list[dict]) -> str:
    """
    Converts list of result dicts into a clean
    formatted string for the conciser LLM prompt.

    Output format:
        ── Source: /services/rag ──
        Title: RAG Applications | Jamaru AI
        Content:
        [heading] RAG Applications
        [text] We build enterprise RAG systems...
    """
    if not results:
        return "No content found."

    parts = []
    for r in results:
        url     = r.get("url", "unknown")
        title   = r.get("title", "")
        content = r.get("content", "")
        conf    = r.get("confidence", 0.0)

        part = (
            f"── Source: {url} ──\n"
            f"Title: {title}\n"
            f"Confidence: {conf:.2f}\n"
            f"Content:\n{content}\n"
        )
        parts.append(part)

    return "\n\n".join(parts)


# ─────────────────────────────────────────
# Main merge pipeline
# ─────────────────────────────────────────

def merge(results: list[dict]) -> str:
    """
    Full merge pipeline:
      1. Filter weak results
      2. Deduplicate by URL
      3. Sort by confidence
      4. Trim content
      5. Format for LLM

    Returns formatted string ready for conciser.py
    """

    print(f"\n🔀 Merger started with {len(results)} results")

    if not results:
        return "No content found."

    # Step 1 — Filter weak
    results = filter_weak(results)
    if not results:
        return "No relevant content found."

    # Step 2 — Deduplicate
    results = deduplicate(results)

    # Step 3 — Sort by confidence
    results = sort_by_confidence(results)

    # Step 4 — Trim content
    results = trim_content(results)

    # Step 5 — Format for LLM
    formatted = format_for_llm(results)

    print(f"✅ Merger done — {len(formatted)} chars ready for conciser")
    return formatted