# Run once in its own cell (fixes the "No module named 'openai'" error):
# pip install -q openai pydantic

import os
import json
import re

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field

client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama",
    #base_url="http://100.117.48.99:8888/v1",
    #api_key=os.environ.get("OPENAI_API_KEY", "none"),
)

document = """Remote Work Policy

Employees can work remotely up to 2 days per week.
Remote work requests should be submitted at least 5 days in advance.
Employees do not need manager approval."""

system_prompt = (
    "You are a careful assistant. You extract facts from documents "
    "and always answer with valid JSON."
)

user_prompt = f"""Here is a document:

{document}

Extract these details and return them as a single JSON object with exactly these fields:
- "policy_name": the name of the policy (text)
- "remote_days": how many days per week remote work is allowed (number)
- "notice_period_days": how many days in advance a request must be submitted (number)
- "manager_approval": whether manager approval is required (true or false)
- "approval_process": any additional details about the approval process (text or null)
- "office_color": the color of the office (text or null)

Return only the JSON object. Do not include any other text."""


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    
    policy_name: str = Field(min_length=1,description="The name of the policy")
    remote_days: int = Field(gt=0, le=7, description="The number of days per week remote work is allowed")
    notice_period_days: int = Field(gt=0,  le=10,description="The number of days in advance a request must be submitted")
    manager_approval: bool
    approval_process: str | None = None  
    office_color: str  | None = None  

response = client.chat.completions.create(
    model="qwen2.5:1.5b-instruct-q4_K_M",
    messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ],
    temperature=0,
)

raw_answer = response.choices[0].message.content
print("Raw text from the model:")
print(raw_answer)

cleaned = re.sub(r"<think>.*?</think>", "", raw_answer, flags=re.DOTALL) # type: ignore
cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned.strip())# type: ignore

data = json.loads(cleaned)
policy = Policy.model_validate(data)


print("Structured result:")
print(policy)

# --- Check each experiment ---
print("\nExperiment 1: do values follow the new document?")
print("  remote_days == 2:", policy.remote_days == 2)
print("  notice_period_days == 5:", policy.notice_period_days == 5)
print("  manager_approval is False:", policy.manager_approval is False)

print("\nExperiment 2: new field approval_process")
print("  in model's answer:", "approval_process" in data, "->", data.get("approval_process"))

print("\nExperiment 3: office_color (not in the document)")
print("  in model's answer:", "office_color" in data, "->", data.get("office_color"))
if data.get("office_color"):
    print("  The model invented a value: hallucination.")
else:
    print("  The model left it empty: it admitted the document doesn't say.")