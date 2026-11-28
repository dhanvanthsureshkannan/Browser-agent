from __future__ import annotations

from config import TARGET_URL
from tree_extractor import extract_tree


def _has_any(text: str, terms: list[str]) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in terms)


def _lines_between(text: str, start: str, end_terms: list[str]) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    start_index = -1

    for index, line in enumerate(lines):
        if start.lower() in line.lower():
            start_index = index + 1
            break

    if start_index == -1:
        return []

    section = []
    for line in lines[start_index:]:
        if any(term.lower() in line.lower() for term in end_terms):
            break
        section.append(line)

    return section


async def answer_deterministic_query(query: str) -> str | None:
    """
    Handles high-value factual website questions without LLM scoring.
    The content still comes from the live site extraction path.
    """
    query_lower = query.lower()

    if _has_any(query_lower, ["where", "located", "location", "address", "office", "headquarter", "hq"]):
        return await _answer_location()

    if _has_any(query_lower, ["delivery model", "delivery models", "how we work", "engagement model"]):
        return await _answer_delivery_models()

    if _has_any(query_lower, ["tech stack", "technology stack", "technologies", "platforms", "tools"]):
        return await _answer_tech_stack()

    return None


async def _answer_location() -> str | None:
    data = await extract_tree(f"{TARGET_URL.rstrip('/')}/about")
    text = data.get("text", "")
    section = _lines_between(text, "WHERE WE ARE", ["Ready to Work Together?"])

    locations = []
    current = ""
    for line in section:
        if any(place in line for place in ["USA", "UAE", "India"]):
            if current:
                locations.append(current.strip())
            current = line
        elif current:
            current += f" - {line}"

    if current:
        locations.append(current.strip())

    if not locations:
        return None

    return "Jamaru is located in:\n" + "\n".join(f"- {location}" for location in locations)


async def _answer_delivery_models() -> str | None:
    data = await extract_tree(TARGET_URL)
    text = data.get("text", "")
    section = _lines_between(text, "HOW WE WORK", ["TECH STACK", "THE STACK", "READY TO BUILD"])

    expected = [
        "Prototype Sprint",
        "Co-Delivery Partnership",
        "Accelerator Ownership",
        "Advisory & Strategy",
    ]

    models = []
    lines = section or text.splitlines()
    for name in expected:
        for index, line in enumerate(lines):
            if name.lower() == line.strip().lower():
                detail = []
                for next_line in lines[index + 1:index + 5]:
                    clean = next_line.strip()
                    if clean in expected:
                        break
                    if clean and clean not in {"01", "02", "03", "04"}:
                        detail.append(clean)
                models.append(f"{name}: {' '.join(detail)}".strip())
                break

    if not models:
        return None

    return "Jamaru has four delivery models:\n" + "\n".join(f"- {model}" for model in models)


async def _answer_tech_stack() -> str | None:
    data = await extract_tree(f"{TARGET_URL.rstrip('/')}/technologies")
    text = data.get("text", "")

    known_platforms = [
        "NVIDIA",
        "Microsoft Azure",
        "Anthropic Claude",
        "OpenAI",
        "Snowflake",
        "Databricks",
        "Google Cloud",
        "LangChain & LangGraph",
    ]
    found = [platform for platform in known_platforms if platform.lower() in text.lower()]

    if not found:
        return None

    return (
        "Jamaru's technology stack includes "
        + ", ".join(found)
        + ". They also mention GPU infrastructure, edge AI, inference optimization, "
        + "enterprise cloud AI, data platforms, agentic workflows, and enterprise search."
    )
