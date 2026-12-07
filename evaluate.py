"""Score the pipeline on documents with known answers (test_cases.json).

How expected values are read:
- a value (e.g. 3, "green", true): the field must match it
- null (any field the document may not state): the field must be
  null, meaning the document doesn't say. A value here counts as an invented answer.
- a field left out of "expected": not scored for that case
"""

import json
import re
from datetime import datetime
from pathlib import Path

import openai

import extractor
from config import API_KEY, BASE_URL, MODEL
from evidence import _norm, check_grounding
from extractor import extract_policy
from logging_setup import setup_logging

setup_logging()

# fields the document may not state, so null is a valid answer
NULLABLE_FIELDS = ("remote_days", "notice_period_days", "manager_approval",
                   "approval_process", "office_color")
EVIDENCE_FIELDS = ("remote_days", "notice_period_days", "manager_approval")
# every answer field that should come with a quote, including the free-text ones
FAITHFUL_FIELDS = EVIDENCE_FIELDS + ("approval_process", "office_color")

# find test_cases.json next to this file, wherever you run it from
TEST_FILE = Path(__file__).parent / "test_cases.json"
test_cases = json.loads(TEST_FILE.read_text())


REPORT: list[str] = []


def say(*args):
    """Print a line and keep it for the saved results file."""
    line = " ".join(str(a) for a in args)
    print(line)
    REPORT.append(line)


def same(actual, expected):
    """Strings compare loosely (case, spacing, trailing period); everything else exactly."""
    if isinstance(actual, str) and isinstance(expected, str):
        return _norm(actual) == _norm(expected)
    return actual == expected


def pct(numerator, denominator):
    return "n/a" if denominator == 0 else f"{numerator / denominator:.0%}"


correct = total = failed_cases = grounding_issues = 0
null_expected = null_correct = 0                 # invented-value check
opt_tp = opt_fp = opt_fn = 0                     # nullable-field precision and recall (all fields)
per_field = {f: {"tp": 0, "fp": 0, "fn": 0} for f in NULLABLE_FIELDS}
values_returned = values_grounded = 0            # faithfulness
first_try = retried = retry_fixed = 0            # retry behaviour

for case in test_cases:
    name = case["name"]
    # a dropped connection gets one retry on a fresh client; any other failure is logged and skipped
    result = None
    error = None
    for try_number in (1, 2):
        try:
            result = extract_policy(case["document"])
            break
        except (openai.APITimeoutError, openai.APIConnectionError) as e:
            error = e
            say(f"[{name}] connection problem on try {try_number}: {e}")
            extractor.client = openai.OpenAI(
                base_url=BASE_URL, api_key=API_KEY, timeout=180.0, max_retries=2)
        except RuntimeError as e:
            # the model never produced a valid answer
            error = e
            break

    if result is None:
        # this case counts as wrong on every field; the run continues with the next case
        failed_cases += 1
        retried += extractor.last_attempts > 1
        total += len(case["expected"])
        null_expected += sum(v is None for v in case["expected"].values())
        say(f"[{name}] FAILED after {extractor.last_attempts} attempts: {error}")
        continue

    if extractor.last_attempts == 1:
        first_try += 1
    else:
        retried += 1
        retry_fixed += 1

    # field accuracy, plus the null check for optional fields
    for field, expected in case["expected"].items():
        actual = getattr(result, field)
        total += 1
        if expected is None:
            null_expected += 1
            if actual is None:
                correct += 1
                null_correct += 1
            else:
                say(f"[{name}] INVENTED {field}: document doesn't say, got {actual!r}")
        elif actual == expected:
            correct += 1
        else:
            say(f"[{name}] MISMATCH {field}: expected {expected}, got {actual}")

    # precision and recall on nullable fields, only where the case states an expectation
    for field in NULLABLE_FIELDS:
        if field not in case["expected"]:
            continue
        expected = case["expected"][field]
        actual = getattr(result, field)
        counts = per_field[field]
        if actual is not None and expected is not None and same(actual, expected):
            opt_tp += 1
            counts["tp"] += 1
        else:
            if actual is not None:
                opt_fp += 1   # predicted a value that is wrong or should be null
                counts["fp"] += 1
            if expected is not None:
                opt_fn += 1   # missed a value the document states
                counts["fn"] += 1

    # faithfulness: does each returned value have a quote that really appears in the document?
    problems = check_grounding(result, case["document"])
    grounding_issues += len(problems)
    for p in problems:
        say(f"[{name}] GROUNDING {p}")
    ungrounded = {p.split(":")[0] for p in problems
                  if "quote not found" in p or "no supporting quote" in p}
    for field in FAITHFUL_FIELDS:
        if getattr(result, field) is not None:
            values_returned += 1
            if field not in ungrounded:
                values_grounded += 1

say(f"\nModel: {MODEL}")
say(f"Cases: {len(test_cases)} (failed to extract: {failed_cases})")
say(f"Field accuracy: {correct}/{total} = {pct(correct, total)}")
say(f"Null accuracy (fields the document doesn't mention): "
      f"{null_correct}/{null_expected} = {pct(null_correct, null_expected)}")
say(f"Nullable fields: precision {pct(opt_tp, opt_tp + opt_fp)}, "
      f"recall {pct(opt_tp, opt_tp + opt_fn)} (TP {opt_tp}, FP {opt_fp}, FN {opt_fn})")
say("Per-field precision and recall (low recall with high null accuracy = model gives up):")
for field, c in per_field.items():
    say(f"  {field:<22} precision {pct(c['tp'], c['tp'] + c['fp']):>5}  "
          f"recall {pct(c['tp'], c['tp'] + c['fn']):>5}  (TP {c['tp']}, FP {c['fp']}, FN {c['fn']})")
say(f"Faithfulness (returned values whose quote is in the document): "
      f"{values_grounded}/{values_returned} = {pct(values_grounded, values_returned)}")
say(f"Retries: first attempt succeeded {first_try}, needed a retry {retried}, "
      f"retry fixed {retry_fixed}, still failed {failed_cases}")
say(f"Grounding warnings: {grounding_issues}")

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)
stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
safe_model = re.sub(r"[^A-Za-z0-9._-]+", "_", MODEL)
out = RESULTS_DIR / f"run_{stamp}_{safe_model}.txt"
header = [f"Run: {stamp}", f"Model: {MODEL}", f"Server: {BASE_URL}",
          f"Test file: {TEST_FILE.name} ({len(test_cases)} cases)", ""]
out.write_text("\n".join(header + REPORT) + "\n")
print(f"\nSaved results to {out}")
