from __future__ import annotations

import asyncio

from config import CONFIDENCE_WEAK, DFS_MAX_DEPTH, DFS_MAX_PAGES, TARGET_URL
from scorer import score_content, score_path
from tree_extractor import extract_tree


class DFSStream:
    """
    Explores one selected path and collects relevant page content.
    """

    def __init__(self, start_url: str, query: str, goal):
        self.start_url = start_url
        self.query = query
        self.goal = goal
        self.pages_visited = 0
        self.collected = []
        self.homepage_text = ""
        self.homepage_url = ""

    async def run(self) -> list[dict]:
        print(f"\nDFS Stream started -> {self.start_url}")
        await self._explore(self.start_url, depth=0)
        print(
            f"DFS Stream done -> {self.start_url} "
            f"({len(self.collected)} results)"
        )
        return self.collected

    async def _explore(self, url: str, depth: int) -> None:
        if depth > DFS_MAX_DEPTH:
            print(f"   Max depth reached at {url}")
            return

        if self.pages_visited >= DFS_MAX_PAGES:
            print("   Max pages reached")
            return

        homepage_text = getattr(self, "homepage_text", None)
        homepage_url = getattr(self, "homepage_url", None)

        if homepage_text and depth == 0 and url == homepage_url:
            print(f"   DFS using preloaded homepage content for: {url}")
            text = homepage_text
            links = []
            page_data = {"title": "", "text": text, "links": links}
        else:
            print(f"   {'  ' * depth}DFS extracting: {url} (depth={depth})")
            page_data = await extract_tree(url)
            text = page_data.get("text", "")
            links = page_data.get("links", [])
            self.pages_visited += 1

        if not text:
            print(f"   {'  ' * depth}Empty content at {url}")
            return

        try:
            content_score = await score_content(self.query, text)
        except Exception as e:
            print(f"   {'  ' * depth}Score error: {e}")
            return

        confidence = content_score.get("confidence", 0.0)
        has_answer = content_score.get("has_answer", False)

        if confidence < CONFIDENCE_WEAK:
            print(
                f"   {'  ' * depth}Stream dies at {url} "
                f"(confidence={confidence:.2f})"
            )
            return

        self.collected.append({
            "url": url,
            "title": page_data.get("title", ""),
            "content": text,
            "confidence": confidence,
            "has_answer": has_answer,
        })

        print(
            f"   {'  ' * depth}Collected: {url} "
            f"(confidence={confidence:.2f}, has_answer={has_answer})"
        )

        if self.goal.depth == 1:
            print(f"   {'  ' * depth}Depth 1 goal - stop here")
            return

        if has_answer and self.goal.depth <= 2:
            print(f"   {'  ' * depth}Answer found - stopping recursion")
            return

        if not self.goal.need_subpages:
            return

        if not links:
            print(f"   {'  ' * depth}No sublinks at {url}")
            return

        try:
            score_tasks = [score_path(self.query, link) for link in links]
            scored_links = await asyncio.gather(*score_tasks)
        except Exception as e:
            print(f"   {'  ' * depth}Sublink scoring error: {e}")
            return

        relevant = [
            s for s in scored_links
            if s["score"] >= CONFIDENCE_WEAK and s["url"] != url
        ]

        if not relevant:
            print(f"   {'  ' * depth}No relevant sublinks at {url}")
            return

        relevant.sort(key=lambda x: x["score"], reverse=True)
        print(f"   {'  ' * depth}Recursing into {len(relevant)} sublinks...")

        explore_tasks = [
            self._explore(link["url"], depth + 1)
            for link in relevant[:DFS_MAX_PAGES]
        ]
        try:
            await asyncio.gather(*explore_tasks)
        except Exception as e:
            print(f"   {'  ' * depth}Recursion error: {e}")


async def run_dfs_stream(
    url: str,
    query: str,
    goal,
    homepage_text: str = "",
    homepage_url: str = "",
) -> list[dict]:
    stream = DFSStream(start_url=url, query=query, goal=goal)
    stream.homepage_text = homepage_text
    stream.homepage_url = homepage_url
    return await stream.run()


async def run_parallel_streams(
    winners: list[dict],
    query: str,
    goal,
) -> list[dict]:
    print(f"\nLaunching {len(winners)} parallel DFS streams...")

    flat = []
    for i in range(0, len(winners), 3):
        batch = winners[i:i + 3]
        print(f"   Batch {i // 3 + 1}: {len(batch)} streams")

        tasks = [
            run_dfs_stream(
                url=w["url"],
                query=query,
                goal=goal,
                homepage_text=w.get("homepage_text", ""),
                homepage_url=w.get("homepage_url", TARGET_URL),
            )
            for w in batch
        ]
        results = await asyncio.gather(*tasks)
        for result in results:
            flat.extend(result)

        if i + 3 < len(winners):
            print("   Waiting 5s between batches...")
            await asyncio.sleep(5)

    print(f"\nTotal pages collected: {len(flat)}")
    return flat
