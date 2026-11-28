# stream_manager.py

from bfs import run_bfs
from dfs import run_parallel_streams


async def run_stream_manager(query: str, goal) -> list[dict]:
    """
    Orchestrates the full BFS → pattern detection → DFS flow.

    Steps:
      1. Run BFS until confidence hit
      2. Get pattern + winners from BFS
      3. Based on pattern → launch right number of DFS streams
      4. Return all collected page results

    Returns:
        list of collected page dicts:
        [
            {
                "url":        "...",
                "title":      "...",
                "content":    "...",
                "confidence": 0.91,
                "has_answer": True
            },
            ...
        ]
    """

    # ── Phase 1: BFS ──
    print(f"\n{'='*50}")
    print(f"🔁 Stream Manager started")
    print(f"   Query: {query}")
    print(f"   Goal depth: {goal.depth}")
    print(f"{'='*50}")

    try:
        pattern, winners = await run_bfs(query, goal)
    except Exception as e:
        print(f"❌ BFS failed: {e}")
        return []

    print(f"\n📊 BFS Result:")
    print(f"   Pattern : {pattern}")
    print(f"   Winners : {len(winners)}")
    for w in winners:
        print(f"     {w['score']:.2f} → {w['url']}")

    # ── Phase 2: Handle each pattern ──

    # ── IRRELEVANT — stop immediately ──
    if pattern == "IRRELEVANT":
        print("\n🔴 Query irrelevant — stopping")
        return []

    # ── SINGLE_WINNER — 1 DFS stream ──
    if pattern == "SINGLE_WINNER":
        print(f"\n🟢 Single winner → 1 DFS stream")
        try:
            results = await run_parallel_streams(
                winners=winners,
                query=query,
                goal=goal
            )
            return results
        except Exception as e:
            print(f"❌ DFS streams failed: {e}")
            return []

    # ── CLUSTER — parallel DFS on high score group ──
    if pattern == "CLUSTER":
        print(f"\n🟠 Cluster → {len(winners)} parallel DFS streams")
        try:
            results = await run_parallel_streams(
                winners=winners,
                query=query,
                goal=goal
            )
            return results
        except Exception as e:
            print(f"❌ DFS streams failed: {e}")
            return []

    # ── ALL_EQUAL — all run as parallel streams ──
    if pattern == "ALL_EQUAL":
        print(f"\n🟡 All equal → {len(winners)} parallel DFS streams")
        try:
            results = await run_parallel_streams(
                winners=winners,
                query=query,
                goal=goal
            )
            return results
        except Exception as e:
            print(f"❌ DFS streams failed: {e}")
            return []

    # Fallback
    print("\n⚠️ Unknown pattern — returning empty")
    return []