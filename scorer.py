# scorer.py

import json
import asyncio
from typing import Any, Dict, List, Tuple
from groq import AsyncGroq
from config import GROQ_API_KEY, GROQ_MODEL, CONFIDENCE_WEAK, GROQ_SCORE_MODEL
from prompts import SCORER_PROMPT, CONTENT_RELEVANCE_PROMPT


client = AsyncGroq(api_key=GROQ_API_KEY)


# ─────────────────────────────────────────
# Score a path (URL + title) before visiting
# Used during BFS — fast, no page load needed
# ─────────────────────────────────────────

async def score_path(query: str, link: Dict[str, Any]) -> Dict[str, Any]:
    """
    Scores a link before visiting it.
    LLM only sees URL path + link name — not full content.
    Keeps BFS fast.

    Input:
        query → user query
        link  → {"name": "Services", "url": "https://jamaru.ai/services"}

    Returns:
        {
            "url":    "https://jamaru.ai/services",
            "name":   "Services",
            "score":  0.91,
            "reason": "..."
        }
    """
    # Extract just the path for the prompt
    url  = link.get("url", "")
    name = link.get("name", "")
    
    if not url:
        return {
            "url":    url,
            "name":   name,
            "score":  0.0,
            "reason": "empty url"
        }
    
    # Fallback: use URL path as name if empty
    if not name:
        # Extract path from URL: /services, /about, etc.
        name = url.replace("https://", "").replace("http://", "")
        # Keep only the path part
        if "/" in name:
            name = "/" + name.split("/", 1)[1]
        if "?" in name:
            name = name.split("?")[0]
    
    path = url.replace("https://", "").replace("http://", "")

    prompt = SCORER_PROMPT.format(
        query=query,
        path=path,
        title=name
    )

    try:
        response = await client.chat.completions.create(
            model=GROQ_SCORE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=100,
        )

        raw = str(response.choices[0].message.content).strip()
        raw = raw.replace("```json", "").replace("```", "").strip()
        data = json.loads(raw)

        score = float(data.get("score", 0.0))
        reason = str(data.get("reason", ""))

        print(f"   scored {score:.2f} → {path} ({reason})")

        return {
            "url":    url,
            "name":   name,
            "score":  score,
            "reason": reason
        }

    except Exception as e:
        print(f"⚠️ score_path failed for {url}: {e}")
        return {
            "url":   url,
            "name":  name,
            "score": 0.0,
            "reason": "scoring failed"
        }


# ─────────────────────────────────────────
# Score actual page content after visiting
# Used during DFS — verifies BFS prediction
# ─────────────────────────────────────────

async def score_content(query: str, content: str) -> Dict[str, Any]:
    trimmed = content[:3000] if len(content) > 3000 else content
    prompt = CONTENT_RELEVANCE_PROMPT.format(query=query, content=trimmed)

    for attempt in range(3):  # retry 3 times
        try:
            response = await client.chat.completions.create(
                model=GROQ_SCORE_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=150,
            )
            raw = str(response.choices[0].message.content).strip()
            raw = raw.replace("```json", "").replace("```", "").strip()
            data = json.loads(raw)
            return {
                "has_answer": bool(data.get("has_answer", False)),
                "confidence": float(data.get("confidence", 0.0)),
                "reason":     str(data.get("reason", ""))
            }
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                wait = (attempt + 1) * 8  # 8s, 16s
                print(f"   ⏳ Rate limit — retrying in {wait}s...")
                await asyncio.sleep(wait)
            else:
                print(f"⚠️ score_content failed: {e}")
                return {"has_answer": False, "confidence": 0.0, "reason": "failed"}

# ─────────────────────────────────────────
# Score pattern detection
# Decides: SINGLE_WINNER / CLUSTER / ALL_EQUAL / IRRELEVANT
# ─────────────────────────────────────────

def detect_pattern(scores: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """
    Analyzes all BFS scores and detects the pattern.

    Returns:
        pattern  → "SINGLE_WINNER" | "CLUSTER" | "ALL_EQUAL" | "IRRELEVANT"
        winners  → list of winning score dicts to pass to DFS streams
    """
    if not scores:
        return "IRRELEVANT", []

    # Filter out failed scores
    valid = [s for s in scores if s["score"] > 0.0]
    if not valid:
        return "IRRELEVANT", []

    values    = [s["score"] for s in valid]
    max_score = max(values)
    min_score = min(values)
    variance  = max_score - min_score

    # ── Pattern 1: All scores too low ──
    if max_score < CONFIDENCE_WEAK:
        print(f"🔴 Pattern: IRRELEVANT (max={max_score:.2f})")
        return "IRRELEVANT", []

    # ── Pattern 2: One clear winner ──
    # Highest is 0.3+ above the rest
    if variance > 0.30:
        winner = max(valid, key=lambda x: x["score"])
        print(f"🟢 Pattern: SINGLE_WINNER → {winner['url']} ({winner['score']:.2f})")
        return "SINGLE_WINNER", [winner]

    # ── Pattern 3: All equal (tight cluster) ──
    # All high scores within 0.10 of each other
    high_scores = [s for s in valid if s["score"] >= CONFIDENCE_WEAK]
    high_values = [s["score"] for s in high_scores]

    if high_scores and (max(high_values) - min(high_values)) <= 0.10:
        print(f"🟡 Pattern: ALL_EQUAL → {len(high_scores)} streams")
        return "ALL_EQUAL", high_scores

    # ── Pattern 4: Cluster — group of high, group of low ──
    winners = [s for s in valid if s["score"] >= 0.50]
    if winners:
        print(f"🟠 Pattern: CLUSTER → {len(winners)} streams")
        return "CLUSTER", winners

    # Fallback
    return "IRRELEVANT", []