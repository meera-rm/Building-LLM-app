"""Main script: extract facts from one document and check them."""

import sys

import openai

from config import BASE_URL
from evidence import check_grounding
from extractor import extract_policy
from logging_setup import setup_logging

setup_logging()

document = """Remote Work Policy

Employees can work remotely up to 2 days per week.
Remote work requests should be submitted at least 5 days in advance.
Employees do not need manager approval."""

# --- Run it, handling network failures ---
try:
    policy = extract_policy(document)
except openai.APITimeoutError:
    sys.exit(f"The LLM server at {BASE_URL} didn't respond in time. Is it running?")
except openai.APIConnectionError:
    sys.exit(f"Couldn't connect to {BASE_URL}. Check VPN, Ollama, or the URL.")
except openai.APIStatusError as e:
    sys.exit(f"The server returned an error {e.status_code}: {e.message}")
except RuntimeError as e:
    sys.exit(str(e))

print("\nStructured result:")
print(policy.model_dump_json(indent=2))

# --- Grounding: are the answers backed by the document? ---
problems = check_grounding(policy, document)
print("\nGrounding check:", "passed" if not problems else f"{len(problems)} problem(s)")
for p in problems:
    print("  -", p)

# --- Check each experiment ---
print("\nExperiment 1: do values follow the new document?")
print("  remote_days == 2:", policy.remote_days == 2)
print("  notice_period_days == 5:", policy.notice_period_days == 5)
print("  manager_approval state (expect not_required):", policy.approval_state)

print("\nExperiment 2: new field approval_process")
print("  value:", policy.approval_process)

print("\nExperiment 3: office_color (not in the document)")
print("  value:", policy.office_color)
if policy.office_color:
    print("  The model invented a value: hallucination.")
else:
    print("  The model left it empty: it admitted the document doesn't say.")
