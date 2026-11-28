# bfs.py

from __future__ import annotations

import asyncio
from tree_extractor import extract_tree
from scorer import score_path, score_content, detect_pattern
from config import (
    CONFIDENCE_STOP,
    BFS_MAX_LEVELS,
    BFS_MAX_URLS,
    TARGET_URL
)

# Always include these pages regardless of scope
ALWAYS_INCLUDE = ["about", "contact", "why-jamaru", "why"]


def filter_by_scope(links: list[dict], scope: list[str]) -> list[dict]:
    """
    Filter links to only match goal scope.
    Always includes about, contact, why pages.
    """
    if not scope:
        return links

    filtered = []
    seen     = set()

    for link in links:
        url  = link.get("url", "").lower()
        name = link.get("name", "").lower()

        # Always include about/contact/why regardless of scope
        for a in ALWAYS_INCLUDE:
            if f"/{a}" in url and url not in seen:
                filtered.append(link)
                seen.add(url)
                break
        else:
            # Match by scope
            for s in scope:
                s = s.lower()
                if (f"/{s}" in url or s in name) and url not in seen:
                    filtered.append(link)
                    seen.add(url)
                    break

    return filtered


async def run_bfs(query: str, goal) -> tuple[str, list[dict]]:
    """
    Starts from homepage, scores all links.
    Stops as soon as confidence threshold is hit.

    Returns:
        pattern → "SINGLE_WINNER" | "CLUSTER" | "ALL_EQUAL" | "IRRELEVANT"
        winners → list of winning links to pass to stream_manager
    """

    print(f"\n🔍 BFS started for query: '{query}'")

    # ── Step 1: Extract homepage ──
    page_data     = await extract_tree(TARGET_URL)
    links         = page_data.get("links", [])
    homepage_text = page_data.get("text", "")

    # ── Step 2: Check homepage content first ──
    print(f"\n🏠 Checking homepage content first...")
    homepage_score      = await score_content(query, homepage_text)
    homepage_confidence = homepage_score.get("confidence", 0.0)
    homepage_has_answer = homepage_score.get("has_answer", False)

    # Only stop at homepage if confidence is HIGH (≥ 0.85)
    # Low confidence (e.g. 0.62 for location) → continue BFS to find better page
    if homepage_has_answer and goal.depth == 1 and homepage_confidence >= 0.85:
        print(
            f"✅ Answer found on homepage! "
            f"(confidence={homepage_confidence:.2f}) Stopping BFS."
        )
        return "SINGLE_WINNER", [{
            "url":           TARGET_URL,
            "name":          "Homepage",
            "score":         homepage_confidence,
            "homepage_text": homepage_text,
            "homepage_url":  TARGET_URL
        }]

    print(
        f"   Homepage confidence {homepage_confidence:.2f} "
        f"— continuing BFS to find better source..."
    )

    if not links:
        print("⚠️ No links found on homepage")
        # Fallback — use homepage even if confidence low
        return "SINGLE_WINNER", [{
            "url":           TARGET_URL,
            "name":          "Homepage",
            "score":         homepage_confidence,
            "homepage_text": homepage_text,
            "homepage_url":  TARGET_URL
        }]

    print(f"\n📶 BFS Level 0")
    print(f"   🏠 HOMEPAGE: Found {len(links)} links")

    # ── Step 3: Filter links by goal scope (always keep about/contact) ──
    scope_links = filter_by_scope(links, goal.scope)
    print(f"   🎯 Scope filtered: {len(links)} → {len(scope_links)} links")

    if not scope_links:
        scope_links = links
        print(f"   ⚠️ Scope filter returned 0 — using all links")

    # ── Step 4: Cap total URLs ──
    scope_links = scope_links[:BFS_MAX_URLS]
    print(f"   Scoring {len(scope_links)} links from level 0...")

    # ── Step 5: Score all links in parallel ──
    score_tasks = [score_path(query, link) for link in scope_links]
    scores      = await asyncio.gather(*score_tasks)

    # ── Step 6: Find confident ones ──
    confident = [s for s in scores if s["score"] >= CONFIDENCE_STOP]
    if homepage_has_answer and homepage_confidence >= 0.60:
        confident.append({
            "url":           TARGET_URL,
            "name":          "Homepage",
            "score":         homepage_confidence,
            "homepage_text": homepage_text,
            "homepage_url":  TARGET_URL
        })

    if confident:
        print(
            f"\n✅ Confidence threshold hit! "
            f"{len(confident)} path(s) above {CONFIDENCE_STOP}"
        )
        # Trim to top 3 to avoid redundant streams
        confident = sorted(confident, key=lambda x: x["score"], reverse=True)[:3]
        print(f"   ✂️ Trimmed to top {len(confident)} winners")

        pattern, winners = detect_pattern(confident)
        return pattern, winners

    # ── Step 7: Nothing hit threshold — use best available ──
    print(f"\n⚠️ Nothing above threshold. Using best available scores...")
    all_scores = sorted(scores, key=lambda x: x["score"], reverse=True)

    # Take top 3 even if below threshold
    top = all_scores[:3]
    if homepage_has_answer and homepage_confidence >= 0.60:
        top.append({
            "url":           TARGET_URL,
            "name":          "Homepage",
            "score":         homepage_confidence,
            "homepage_text": homepage_text,
            "homepage_url":  TARGET_URL
        })
    pattern, winners = detect_pattern(top)

    # If still irrelevant, fallback to homepage
    if pattern == "IRRELEVANT" or not winners:
        print("⚠️ All scores low — falling back to homepage content")
        return "SINGLE_WINNER", [{
            "url":           TARGET_URL,
            "name":          "Homepage",
            "score":         homepage_confidence,
            "homepage_text": homepage_text,
            "homepage_url":  TARGET_URL
        }]

    return pattern, winners


async def get_homepage_links() -> list[dict]:
    """Extracts all links from homepage."""
    print(f"🏠 Extracting homepage links: {TARGET_URL}")
    page_data = await extract_tree(TARGET_URL)
    links     = page_data.get("links", [])
    print(f"   Found {len(links)} links on homepage")
    return links
