"""Score the pipeline on documents with known answers (test_cases.json)."""

import json
import sys
from pathlib import Path

import openai

from config import BASE_URL, MODEL
from evidence import check_grounding
from extractor import extract_policy
from logging_setup import setup_logging

setup_logging()

# find test_cases.json next to this file, wherever you run it from
TEST_FILE = Path(__file__).parent / "test_cases.json"
test_cases = json.loads(TEST_FILE.read_text())

correct = total = failed_cases = grounding_issues = 0

for case in test_cases:
    name = case["name"]
    try:
        result = extract_policy(case["document"])
    except (openai.APITimeoutError, openai.APIConnectionError):
        sys.exit(f"Couldn't reach the LLM server at {BASE_URL}. Is it running?")
    except RuntimeError as e:
        # the model never produced a valid answer: every field counts as wrong
        failed_cases += 1
        total += len(case["expected"])
        print(f"[{name}] FAILED: {e}")
        continue

    for field, expected in case["expected"].items():
        total += 1
        actual = getattr(result, field)
        if actual == expected:
            correct += 1
        else:
            print(f"[{name}] MISMATCH {field}: expected {expected}, got {actual}")

    problems = check_grounding(result, case["document"])
    grounding_issues += len(problems)
    for p in problems:
        print(f"[{name}] GROUNDING {p}")

print(f"\nModel: {MODEL}")
print(f"Cases: {len(test_cases)} (failed to extract: {failed_cases})")
print(f"Field accuracy: {correct}/{total} = {correct / total:.0%}")
print(f"Grounding warnings: {grounding_issues}")
