# classifier.py

from groq import AsyncGroq
from config import GROQ_API_KEY, GROQ_MODEL
from prompts import CLASSIFIER_PROMPT, CASUAL_PROMPT


client = AsyncGroq(api_key=GROQ_API_KEY)


async def classify(message: str) -> str:
    """
    Returns 'casual' or 'company'
    """
    prompt = CLASSIFIER_PROMPT.format(message=message)

    response = await client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,        # deterministic — no randomness
        max_tokens=10,        # only need one word back
    )

    result = str(response.choices[0].message.content).strip().lower()

    # Safety fallback — if LLM returns anything unexpected
    if result not in ["casual", "company"]:
        return "company"

    return result


async def casual_reply(message: str) -> str:
    """
    Generates a warm receptionist reply for casual messages
    """
    prompt = CASUAL_PROMPT.format(message=message)

    response = await client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,      # slightly creative for natural tone
        max_tokens=100,
    )

    return str(response.choices[0].message.content).strip()