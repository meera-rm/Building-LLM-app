"""Talks to the LLM: builds the prompt, calls the model, parses and validates."""

import json
import logging
import re

from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam
from pydantic import ValidationError

from config import API_KEY, BASE_URL, MODEL
from evidence import enforce_approval_rule
from schemas import PolicyWithEvidence

log = logging.getLogger(__name__)

# how many model calls the most recent extract_policy() call used (1 = no retry)
last_attempts = 0

client = OpenAI(
    base_url=BASE_URL,
    api_key=API_KEY,
    timeout=180.0,
    max_retries=2,
)

SYSTEM_PROMPT = (
    "You are a careful assistant. You extract facts from documents "
    "and always answer with valid JSON."
)


def build_user_prompt(document: str) -> str:
    #- earlier "notice_period_days": how many days in advance a request must be submitted (number)
    return f"""Here is a document:

{document}

Extract these details and return them as a single JSON object with exactly these fields:
- "policy_name": the name of the policy (text)
- "remote_days": how many days per week remote work is allowed (number)
- "notice_period_days": how many days in advance a request must be submitted, as a number of days (convert weeks to days: 1 week = 7 days)
- "manager_approval": true if the document says manager approval is required, false if it says approval is not required, null if the document does not mention approval at all
- "approval_process": any additional details about the approval process (text or null)
- "office_color": the color of the office (text or null)
- "evidence": an object with the keys "remote_days", "notice_period_days" and
  "manager_approval", each set to the exact sentence copied from the document
  that supports that value (null if the document doesn't say)

Use null when the document does not say. Never guess: if the document does not state a value, use null, and never write an evidence sentence that is not in the document.
Return only the JSON object. Do not include any other text."""


def extract_json(text: str) -> dict:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)  # first { ... last }
    if not match:
        raise ValueError(f"No JSON object found in model output: {text[:200]!r}")
    return json.loads(match.group(0))


def extract_policy(document: str, max_attempts: int = 3) -> PolicyWithEvidence:
    global last_attempts
    # build the conversation ONCE so retries can add to it
    messages: list[ChatCompletionMessageParam] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(document)},
    ]
    last_error = None

    for attempt in range(1, max_attempts + 1):
        last_attempts = attempt
        log.info("Calling model=%s at %s (attempt %d)", MODEL, BASE_URL, attempt)
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0,
        )
        raw_answer = response.choices[0].message.content or ""
        log.debug("Raw answer:\n%s", raw_answer)

        try:
            data = extract_json(raw_answer)
            result = PolicyWithEvidence.model_validate(data)
            return enforce_approval_rule(result, document)
        except (ValueError, json.JSONDecodeError, ValidationError) as e:
            last_error = e
            log.warning("Attempt %d failed: %s", attempt, e)
            # show the model its mistake and ask for a fix
            messages.append({"role": "assistant", "content": raw_answer})
            messages.append({
                "role": "user",
                "content": f"That answer was invalid: {e}\n"
                           "Return only a corrected JSON object.",
            })

    raise RuntimeError(f"Extraction failed after {max_attempts} attempts: {last_error}")
