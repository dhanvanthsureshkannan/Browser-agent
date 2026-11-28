# goal_decomposer.py

import json
from groq import AsyncGroq
from config import GROQ_API_KEY, GROQ_MODEL
from prompts import GOAL_DECOMPOSER_PROMPT


client = AsyncGroq(api_key=GROQ_API_KEY)


class Goal:
    """
    Holds everything the agent needs to know
    before it starts browsing
    """
    def __init__(
        self,
        intent: str,
        depth: int,
        scope: list[str],
        need_subpages: bool,
        stop_condition: str
    ):
        self.intent        = intent
        self.depth         = depth
        self.scope         = scope
        self.need_subpages = need_subpages
        self.stop_condition = stop_condition

    def __repr__(self):
        return (
            f"Goal(\n"
            f"  intent        = {self.intent}\n"
            f"  depth         = {self.depth}\n"
            f"  scope         = {self.scope}\n"
            f"  need_subpages = {self.need_subpages}\n"
            f"  stop_condition= {self.stop_condition}\n"
            f")"
        )


async def decompose_goal(query: str) -> Goal:
    """
    Sends query to LLM and returns a Goal object
    with intent, depth, scope, need_subpages, stop_condition
    """
    prompt = GOAL_DECOMPOSER_PROMPT.format(query=query)

    response = await client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,       # deterministic
        max_tokens=200,
    )

    raw = str(response.choices[0].message.content).strip()

    # Clean markdown fences if LLM adds them
    raw = raw.replace("```json", "").replace("```", "").strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback — safe defaults if LLM output is malformed
        print(f"⚠️ Goal decomposer JSON parse failed. Raw: {raw}")
        data = {
            "intent": query,
            "depth": 2,
            "scope": ["services"],
            "need_subpages": True,
            "stop_condition": "found enough information to answer"
        }

    goal = Goal(
        intent         = str(data.get("intent", query)),
        depth          = int(data.get("depth", 2)),
        scope          = list(data.get("scope", ["services"])),
        need_subpages  = bool(data.get("need_subpages", True)),
        stop_condition = str(data.get("stop_condition", "found answer"))
    )

    print(f"🎯 Goal decomposed:\n{goal}")
    return goal