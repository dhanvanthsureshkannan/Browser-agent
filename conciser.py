# conciser.py

import re

from groq import AsyncGroq
from config import GROQ_API_KEY, GROQ_MODEL, TELEGRAM_MAX_CHARS
from prompts import CONCISER_PROMPT


client = AsyncGroq(api_key=GROQ_API_KEY)


def strip_source_tags(text: str) -> str:
    """
    Older prompts asked the LLM to add [source: /path].
    Keep replies conversational even if a model still emits them.
    """
    text = re.sub(r"\s*\[source:\s*[^\]]+\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


# ─────────────────────────────────────────
# Main conciser
# ─────────────────────────────────────────

async def make_concise(merged_content: str, query: str) -> str:

    if not merged_content or merged_content == "No content found.":
        return (
            "I couldn't find relevant information on our website "
            "for that query.\n"
            "Please contact us at https://jamaru.ai/contact"
        )

    prompt = CONCISER_PROMPT.format(
        query=query,
        merged_content=merged_content
    )

    try:
        response = await client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=1000,
        )
        return strip_source_tags(str(response.choices[0].message.content))

    except Exception as e:
        error_msg = str(e)
        print(f"❌ Conciser failed: {error_msg}")

        # ── Rate limit → return raw content directly ──
        if "rate_limit" in error_msg or "429" in error_msg:
            return (
                "⚠️ I'm temporarily over my AI quota. "
                "Here's what I found on the site:\n\n"
                + merged_content[:1000]
                + "\n\nFor full details visit: https://jamaru.ai"
            )

        return (
            "I found some information but had trouble formatting it. "
            "Please visit https://jamaru.ai or try again shortly."
        )

# ─────────────────────────────────────────
# Telegram message splitter
# ─────────────────────────────────────────

def split_for_telegram(text: str) -> str:
    """
    Telegram has a 4096 character limit per message.
    If answer is too long, trim cleanly at last
    sentence boundary before the limit.
    """
    if len(text) <= TELEGRAM_MAX_CHARS:
        return text

    # Trim at last sentence boundary
    trimmed = text[:TELEGRAM_MAX_CHARS - 100]
    last_period = trimmed.rfind(".")

    if last_period > 0:
        trimmed = trimmed[:last_period + 1]

    trimmed += (
        "\n\n_For more details visit: https://jamaru.ai_"
    )

    print(f"⚠️  Answer trimmed to {len(trimmed)} chars for Telegram")
    return trimmed


# ─────────────────────────────────────────
# No results handler
# ─────────────────────────────────────────

def no_results_reply(query: str) -> str:
    """
    Standard reply when BFS returns IRRELEVANT pattern.
    Query has nothing to do with the company.
    """
    return (
        f"I'm sorry, I couldn't find information related to "
        f"'{query}' on our website.\n\n"
        f"Here's what I can help you with:\n"
        f"• Our services and expertise\n"
        f"• Industries we serve\n"
        f"• Technologies we use\n"
        f"• Case studies and resources\n"
        f"• How to contact us\n\n"
        f"Feel free to ask about any of these!"
    )
