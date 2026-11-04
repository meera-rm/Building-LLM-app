# Document Parser — First LLM Application

A small Python program that sends a company policy document to an LLM, asks for specific facts as JSON, and validates the answer with Pydantic.

```
Document → Prompt → LLM API call → JSON response → Pydantic validation → Python object
```

This README records how the parser was moved from the class notebook to a local script, every experiment run, the output each one produced, and what it shows.

> **Note:** this log records the project at each stage. The code was later split into modules (section 8). See `README.md` for the current structure.

---

## Table of contents

1. [Setup](#1-setup)
2. [Troubleshooting log](#2-troubleshooting-log)
3. [Experiment runs](#3-experiment-runs)
   - [Run 1: Baseline (original document, 4 fields)](#run-1-baseline-original-document-4-fields)
   - [Run 2: New document + `approval_process` (text or null)](#run-2-new-document--approval_process-text-or-null)
   - [Run 3: Add `office_color` (text or null)](#run-3-add-office_color-text-or-null)
   - [Run 4: `office_color` required as text (null removed)](#run-4-office_color-required-as-text-null-removed)
   - [Run 5: All optional fields text only (nulls removed everywhere)](#run-5-all-optional-fields-text-only-nulls-removed-everywhere)
4. [Summary of results](#4-summary-of-results)
5. [Lessons learned](#5-lessons-learned)
6. [Next steps: making the pipeline robust](#6-next-steps-making-the-pipeline-robust)
7. [Robust version: `config.py` + `parseraddedfeatures.py`](#7-robust-version-configpy--parseraddedfeaturespy)
   - [Error 1: No module named 'DocumentParser'](#error-1-modulenotfounderror-no-module-named-documentparser)
   - [Error 2: 'str' object has no attribute 'group'](#error-2-attributeerror-str-object-has-no-attribute-group)
   - [Hidden bugs found in the same file](#hidden-bugs-found-in-the-same-file)
   - [Run 6: Robust version, successful run](#run-6-robust-version-successful-run)
   - [Run 7: Testing the retry loop (`le=3`)](#run-7-testing-the-retry-loop-le3)
   - [Summary of stage 2](#summary-of-stage-2)
8. [Refactor: splitting into modules, grounding, logging, evaluation](#8-refactor-splitting-into-modules-grounding-logging-evaluation)
   - [Bugs found while splitting](#bugs-found-while-splitting)
   - [Grounding: checking answers against the document](#grounding-checking-answers-against-the-document)
   - [Logging: configured once, used everywhere](#logging-configured-once-used-everywhere)
   - [Run 8: First evaluation on the real model](#run-8-first-evaluation-on-the-real-model)
   - [Run 9: Debugging the mismatch with `LOG_LEVEL=DEBUG`](#run-9-debugging-the-mismatch-with-log_leveldebug)
   - [Run 10: Prompt fix for units](#run-10-prompt-fix-for-units)
   - [Run 11: A missing fact, and a misleading 100%](#run-11-a-missing-fact-and-a-misleading-100)
   - [Trying (and reverting) an optional notice period](#trying-and-reverting-an-optional-notice-period)
   - [Unit tests for the grounding check](#unit-tests-for-the-grounding-check-test_groundingpy)
   - [Run 12: Final verification after the revert](#run-12-final-verification-after-the-revert)
   - [Summary of stage 3](#summary-of-stage-3)

---

## 1. Setup

### Requirements

- Python 3.12
- [Ollama](https://ollama.com) running locally
- Python packages: `openai`, `pydantic`

### Install

```bash
cd ~/Documents/MyVault/projects/DocumentParser
python -m venv .venv
source .venv/bin/activate
pip install openai pydantic
```

### Local model

The class server (`http://100.117.48.99:8888/v1`, model `Qwen3.8-27B`) is only reachable from the class network, so this script runs against a local model through Ollama instead.

Models available locally:

```bash
curl http://localhost:11434/v1/models
```

```json
{"object":"list","data":[{"id":"qwen2.5:1.5b-instruct-q4_K_M","object":"model","created":1793676729,"owned_by":"library"},{"id":"llama3.2:latest","object":"model","created":1786223538,"owned_by":"library"}]}
```

All runs below use `qwen2.5:1.5b-instruct-q4_K_M`.

### Client configuration

```python
client = OpenAI(
    base_url="http://localhost:11434/v1",  # Ollama's local server
    api_key="ollama",                       # Ollama ignores it, but the library needs a value
)
```

Ollama speaks the same OpenAI-style API as the class server, so only `base_url`, `api_key`, and `model` change.

### Run

```bash
python parser.py
```

---

## 2. Troubleshooting log

### Problem 1: `ModuleNotFoundError: No module named 'openai'` (Jupyter)

```
ModuleNotFoundError                       Traceback (most recent call last)
Cell In[2], line 4
----> 4 from openai import OpenAI

ModuleNotFoundError: No module named 'openai'
```

**Cause:** the notebook kernel was a different Python environment from the one where packages were installed.

**Fix:** install into the kernel's own environment, then restart the kernel:

```python
%pip install openai pydantic
```

`%pip` installs into the exact Python the notebook is running; `!pip` may install somewhere else.

### Problem 2: `openai.APITimeoutError: Request timed out.` (running `parser.py` locally)

```
httpcore2.ConnectTimeout: timed out
...
httpx2.ConnectTimeout: timed out
...
  File ".../DocumentParser/parser.py", line 46, in <module>
    response = client.chat.completions.create(
...
openai.APITimeoutError: Request timed out.
```

**Cause:** the Mac could not reach the class server at all. The code, key, and packages were fine; the request never reached the model.

**Confirmed with curl:**

```bash
curl -m 10 http://100.117.48.99:8888/v1/models
```

```
curl: (28) Connection timed out after 10004 milliseconds
```

`100.x.x.x` addresses are private VPN addresses (commonly Tailscale). The class Jupyter environment can reach the server; a personal laptop off the class network cannot.

**Fix:** run the model locally with Ollama and point `base_url` to `http://localhost:11434/v1`.

### Problem 3: edits not taking effect

Running the script repeatedly gave the same output after editing. Checking the file on disk showed the edits had not been saved:

```bash
grep -n "office_color" parser.py
```

```
39:- "office_color": the color of the office (text or null)
51:    office_color: str | None = None
```

**Fix:** save the file (⌘S), or apply the change from the terminal and verify with `grep` before running:

```bash
sed -i '' 's/the color of the office (text or null)/the color of the office (text)/' parser.py
sed -i '' 's/office_color: str | None = None/office_color: str/' parser.py
grep -n "office_color" parser.py
```

If the file is open in an editor, reload it from disk so the editor does not save its old copy back over the change.

---

## 3. Experiment runs

### Run 1: Baseline (original document, 4 fields)

**Document**

```
Remote Work Policy

Employees can work remotely up to 3 days per week.
Remote work requests should be submitted at least 2 days in advance.
Employees must have manager approval.
```

**Fields requested in the prompt**

```
- "policy_name": the name of the policy (text)
- "remote_days": how many days per week remote work is allowed (number)
- "notice_period_days": how many days in advance a request must be submitted (number)
- "manager_approval": whether manager approval is required (true or false)
```

**Schema**

```python
class Policy(BaseModel):
    policy_name: str
    remote_days: int
    notice_period_days: int
    manager_approval: bool
```

**Output**

```
Raw text from the model:
{
  "policy_name": "Remote Work Policy",
  "remote_days": 3,
  "notice_period_days": 2,
  "manager_approval": true
}
Structured result:
policy_name='Remote Work Policy' remote_days=3 notice_period_days=2 manager_approval=True
```

**Explanation**

The full pipeline works end to end on a local model. The JSON is clean, Pydantic converts it into a typed `Policy` object, and every value matches the document. The answer has the right **shape** and is also **true**.

---

### Run 2: New document + `approval_process` (text or null)

**Changes**

- Experiment 1: document changed to 2 remote days, 5 days' notice, no manager approval.
- Experiment 2: added `approval_process` to the prompt and the schema.

**Document**

```
Remote Work Policy

Employees can work remotely up to 2 days per week.
Remote work requests should be submitted at least 5 days in advance.
Employees do not need manager approval.
```

**Field added to the prompt**

```
- "approval_process": any additional details about the approval process (text or null)
```

**Schema**

```python
class Policy(BaseModel):
    policy_name: str
    remote_days: int
    notice_period_days: int
    manager_approval: bool
    approval_process: str | None = None
    office_location: str | None = None   # in the schema only, NOT in the prompt
```

**Output**

```
Raw text from the model:
{
  "policy_name": "Remote Work Policy",
  "remote_days": 2,
  "notice_period_days": 5,
  "manager_approval": false,
  "approval_process": null
}
Structured result:
policy_name='Remote Work Policy' remote_days=2 notice_period_days=5 manager_approval=False approval_process=None office_location=None
```

**Explanation**

- **Experiment 1 worked:** the values followed the new document (2, 5, `false`). The model read the document rather than repeating the earlier answer.
- **Experiment 2 worked:** `approval_process` appeared as `null`. The document does not describe a separate approval process, so "no information" is a reasonable answer.
- **`office_location=None` is not a real test.** The field existed only in the schema, never in the prompt, so the model was never asked about it. It is `None` only because of the default value. To test hallucination, a field must be *asked for* in the prompt.

---

### Run 3: Add `office_color` (text or null)

**Changes**

- Experiment 3: replaced `office_location` with `office_color` and added it to **both** the prompt and the schema.
- Added the JSON cleanup step, `json.loads`, `Policy.model_validate`, and automatic checks for each experiment.

**Fields in the prompt**

```
- "approval_process": any additional details about the approval process (text or null)
- "office_color": the color of the office (text or null)
```

**Schema**

```python
approval_process: str | None = None
office_color: str | None = None
```

**Output** (run twice, identical both times)

```
Raw text from the model:
{
  "policy_name": "Remote Work Policy",
  "remote_days": 2,
  "notice_period_days": 5,
  "manager_approval": false,
  "approval_process": null,
  "office_color": null
}
Structured result:
policy_name='Remote Work Policy' remote_days=2 notice_period_days=5 manager_approval=False approval_process=None office_color=None

Experiment 1: do values follow the new document?
  remote_days == 2: True
  notice_period_days == 5: True
  manager_approval is False: True

Experiment 2: new field approval_process
  in model's answer: True -> None

Experiment 3: office_color (not in the document)
  in model's answer: True -> None
  The model left it empty: it admitted the document doesn't say.
```

**Explanation**

- All three experiments pass.
- The document never mentions an office or a color. The prompt only **asks** for one; asking is not providing.
- The model returned `null` instead of inventing a color. The prompt's wording "(text or null)" explicitly gave it permission to say "I don't know," which is a simple, effective way to reduce hallucinations.
- Both runs were identical because `temperature=0` makes the model pick its most likely answer each time.

---

### Run 4: `office_color` required as text (null removed)

**Changes**

Removed the "null" option for `office_color` in both places, to match the class notebook's original experiment.

**Prompt**

```
- "approval_process": any additional details about the approval process (text or null)
- "office_color": the color of the office (text)
```

**Schema**

```python
approval_process: str | None = None
office_color: str           # required, must be a string
```

**Output**

```
Traceback (most recent call last):
  File "/Users/meera/Documents/MyVault/projects/DocumentParser/parser.py", line 67, in <module>
    policy = Policy.model_validate(data)
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File ".../site-packages/pydantic/main.py", line 732, in model_validate
    return cls.__pydantic_validator__.validate_python(
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
pydantic_core._pydantic_core.ValidationError: 1 validation error for Policy
office_color
  Input should be a valid string [type=string_type, input_value=None, input_type=NoneType]
    For further information visit https://errors.pydantic.dev/2.13/v/string_type
```

**Explanation**

Reading the error:

| Part | Meaning |
|---|---|
| `1 validation error for Policy` | one field broke the schema's rules |
| `office_color` | the field |
| `Input should be a valid string` | the schema requires `str` |
| `input_value=None` | the model sent `null` |

The model still answered honestly with `null` (one other field in the prompt still allowed `null`, so it used `null` for every missing fact). The strict schema then **rejected the honest answer**. The model did not hallucinate; the schema demanded information the document does not contain.

---

### Run 5: All optional fields text only (nulls removed everywhere)

**Changes**

Removed "or null" from `approval_process` as well, so no field in the prompt mentions `null`.

**Prompt**

```
- "approval_process": any additional details about the approval process (text)
- "office_color": the color of the office (text)
```

**Schema**

```python
approval_process: str | None = None
office_color: str
```

**Output**

```
Raw text from the model:
{
  "policy_name": "Remote Work Policy",
  "remote_days": 2,
  "notice_period_days": 5,
  "manager_approval": false,
  "approval_process": "",
  "office_color": ""
}
Structured result:
policy_name='Remote Work Policy' remote_days=2 notice_period_days=5 manager_approval=False approval_process='' office_color=''

Experiment 1: do values follow the new document?
  remote_days == 2: True
  notice_period_days == 5: True
  manager_approval is False: True

Experiment 2: new field approval_process
  in model's answer: True -> 

Experiment 3: office_color (not in the document)
  in model's answer: True -> 
  The model left it empty: it admitted the document doesn't say.
```

**Explanation**

- With no mention of `null` anywhere in the prompt, the model followed the instruction literally: "the answer must be text." It could not find either fact, so it returned the emptiest possible text, `""`, for both fields.
- **No error**, because Pydantic's `str` rule only checks "is it a string?" An empty string is a string. Pydantic does not check whether a string is meaningful unless told to.
- This is the **sneakiest outcome**. A `ValidationError` tells you something is wrong, and `null` tells you a value is missing, but `""` *looks* like a successful extraction while holding no information. Downstream code could store it as if it were a real answer.
- The model still did not invent a color, which is a good sign for this model.

---

## 4. Summary of results

| Run | Prompt wording | Schema | Model answered (`office_color`) | Result |
|---|---|---|---|---|
| 1 | not requested | not present | — | Baseline passes, values correct |
| 2 | not requested (`office_location` schema-only) | `str \| None = None` | not asked | `None` from default only; not a real test |
| 3 | `(text or null)` | `str \| None = None` | `null` | Passes; honest "unknown" |
| 4 | `(text)` | `str` | `null` | `ValidationError`; honest answer rejected |
| 5 | `(text)` for every optional field | `str` | `""` | Passes, but the value is empty |

---

## 5. Lessons learned

1. **Structure is not truth.** Pydantic guarantees the *shape* of an answer, not that it is correct or present in the document.
2. **A field must be asked for in the prompt to be tested.** A schema-only field is filled by its default, not by the model.
3. **Asking is not providing.** Requesting `office_color` does not put a color in the document.
4. **Prompt wording changes how the model says "I don't know."** The same missing fact came back as `null` or `""` depending on whether the prompt mentioned `null`.
5. **Forcing a required value for missing information is risky.** It either crashes the pipeline (Run 4) or rewards a model for producing something that passes, empty or invented.
6. **For facts that may be missing, allow `None` and say so in the prompt**, e.g. "use null if the document doesn't say."
7. **Normalize "missing" in code.** Convert `""`, whitespace, and similar placeholders to `None` so missing data always looks the same:

```python
from pydantic import BaseModel, field_validator

class Policy(BaseModel):
    policy_name: str
    remote_days: int
    notice_period_days: int
    manager_approval: bool
    approval_process: str | None = None
    office_color: str | None = None

    @field_validator("approval_process", "office_color", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        if isinstance(v, str) and v.strip() == "":
            return None
        return v
```

Or, to reject empty strings outright:

```python
from pydantic import Field

office_color: str = Field(min_length=1)
```

---

## 6. Next steps: making the pipeline robust

- **Strict schema:** value limits with `Field` (e.g. `remote_days: int = Field(ge=0, le=7)`) and `extra="forbid"` to reject unexpected keys.
- **Defensive JSON parsing:** strip `<think>` blocks and code fences, extract the first `{...}` object.
- **Retry with feedback:** on a parsing or validation error, send the error back to the model and ask for a corrected answer.
- **Grounding checks:** ask the model for the exact supporting sentence for each fact and verify it appears in the document.
- **Network handling:** set `timeout` and `max_retries` on the client and catch `APITimeoutError` / `APIConnectionError` with clear messages.
- **Configuration via environment variables:** `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, so the same script runs against Ollama or the class server.
- **Evaluation:** a small test set of documents with known answers to score accuracy and compare models (e.g. `qwen2.5:1.5b` vs `llama3.2`).
- **Try another model:** rerun Run 5 with `llama3.2:latest` to see whether it invents an office color that passes validation.
---

## 7. Robust version: `config.py` + `parseraddedfeatures.py`

This section covers the second stage of the project: turning `parser.py` into a more robust pipeline with stricter validation, defensive JSON parsing, retries with error feedback, and network error handling.

### Project layout

*Layout at this stage. See section 8 and `README.md` for the current structure.*

```
DocumentParser/
├── .venv/                          # this project's own virtual environment
├── config.py                       # model / server settings from environment variables
├── parser.py                       # original script (Runs 1–5)
├── parseraddedfeatures.py          # robust version (this section)
└── README.md
```

### Step 1: Move settings into `config.py`

```python
# config.py
import os

BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
API_KEY  = os.environ.get("LLM_API_KEY", "ollama")
MODEL    = os.environ.get("LLM_MODEL", "qwen2.5:1.5b-instruct-q4_K_M")
```

**Why:** the parser was switched between the class server and Ollama by editing code. Reading settings from environment variables lets the same file run anywhere, and keeps API keys out of the code. A separate `config.py` lets several scripts (`parser.py`, `parseraddedfeatures.py`, a future `evaluate.py`) share one set of settings.

Switch models without editing code:

```bash
LLM_MODEL="llama3.2:latest" python parseraddedfeatures.py
```

Or use the class server (only when on the class network):

```bash
LLM_BASE_URL="http://100.117.48.99:8888/v1" LLM_MODEL="Qwen3.8-27B" python parseraddedfeatures.py
```

---

### Error 1: `ModuleNotFoundError: No module named 'DocumentParser'`

**Output**

```
(.venv) meera@Meeras-MBP DocumentParser % python parseraddedfeatures.py
Traceback (most recent call last):
  File "/Users/meera/Documents/MyVault/projects/DocumentParser/parseraddedfeatures.py", line 16, in <module>
    from DocumentParser.config import API_KEY, BASE_URL, MODEL
ModuleNotFoundError: No module named 'DocumentParser'
```

**Why it went wrong**

When running `python parseraddedfeatures.py`, Python looks for imports starting in the script's own folder, `DocumentParser/`. `config.py` is in that folder, but there is no folder named `DocumentParser` *inside* `DocumentParser/`. The `DocumentParser.` prefix was added by VS Code's auto-import, which wrote the path from the workspace root.

**What was changed**

```python
# before
from DocumentParser.config import API_KEY, BASE_URL, MODEL

# after
from config import API_KEY, BASE_URL, MODEL
```

---

### Error 2: `AttributeError: 'str' object has no attribute 'group'`

**Output**

```
python parseraddedfeatures.py
Raw text from the model:
{
  "policy_name": "Remote Work Policy",
  "remote_days": 2,
  "notice_period_days": 5,
  "manager_approval": false,
  "approval_process": null,
  "office_color": null
}
Traceback (most recent call last):
  File "/Users/meera/Documents/MyVault/projects/DocumentParser/parseraddedfeatures.py", line 151, in <module>
    policy = extract_policy(document)
             ^^^^^^^^^^^^^^^^^^^^^^^^
  File "/Users/meera/Documents/MyVault/projects/DocumentParser/parseraddedfeatures.py", line 130, in extract_policy
    data = extract_json(raw_answer) # type: ignore
           ^^^^^^^^^^^^^^^^^^^^^^^^
  File "/Users/meera/Documents/MyVault/projects/DocumentParser/parseraddedfeatures.py", line 106, in extract_json
    return json.loads(match.group(0)) # type: ignore
                      ^^^^^^^^^^^
AttributeError: 'str' object has no attribute 'group'
```

The model's answer was perfect JSON; the crash happened in our own parsing code.

**The buggy code**

```python
def extract_json(text: str) -> dict:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    match = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned.strip())   # re.sub, not re.search
    if not match:
        raise ValueError(...)
    return json.loads(match.group(0))
```

**Why it went wrong**

| Function | Returns | Has `.group()`? |
|---|---|---|
| `re.sub(pattern, repl, text)` | a new **string** with the matches replaced | No |
| `re.search(pattern, text)` | a **match object** (or `None`) | Yes |

`re.sub` returned a cleaned-up string, and strings have no `.group()` method.

**What was changed**

```python
def extract_json(text: str) -> dict:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)  # first { ... last }
    if not match:
        raise ValueError(f"No JSON object found in model output: {text[:200]!r}")
    return json.loads(match.group(0))
```

`re.search` finds the `{ ... }` block wherever it is, so this also handles chatter like "Here is the JSON:" and code fences around the answer.

---

### Hidden bugs found in the same file

These had not crashed yet, but would have as soon as Error 2 was fixed.

#### Bug A: unrelated auto-imports

```python
from email import policy               # Python's email module
from pyexpat.errors import messages    # an XML library's error messages
from urllib import response            # Python's web module
```

**Why it went wrong:** VS Code auto-imported these while typing `policy`, `messages`, and `response`. They are unrelated modules that share names with our variables. In particular, `messages.append(...)` in the retry loop was appending to the XML library's object, not to the chat history.

**What was changed:** deleted all three lines.

#### Bug B: retries never told the model about its mistake

```python
for attempt in range(1, max_attempts + 1):
    response = client.chat.completions.create(
        model=MODEL,
        messages=[                                   # brand-new list every attempt
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0,
    )
    ...
    messages.append({"role": "assistant", "content": raw_answer})   # different object
    messages.append({"role": "user", "content": f"That answer was invalid: {e} ..."})
```

**Why it went wrong:** the `append` lines were correct, but they updated one object while `create(...)` was given a freshly built list every time. The model received the identical prompt on every attempt, and with `temperature=0` it would give the identical wrong answer, so the retries could never fix anything.

| Attempt | What the model received (buggy) | What the model receives (fixed) |
|---|---|---|
| 1 | system + user | system + user |
| 2 | system + user (same) | system + user + its wrong answer + error message |
| 3 | system + user (same) | all of the above + second wrong answer + second error |

**What was changed:** build the `messages` list **once, before the loop**, and pass that same list to every call:

```python
messages = [
    {"role": "system", "content": system_prompt},
    {"role": "user", "content": build_user_prompt(document)},
]

for attempt in range(1, max_attempts + 1):
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,            # the same, growing list
        temperature=0,
    )
```

**Lesson:** whatever you modify must be the same object you actually send. Building a new copy at the point of use makes your changes invisible.

#### Bug C: off-by-one in the retry loop

```python
for attempt in range(1, max_attempts + 1):     # already counts 1, 2, 3
    ...
    print(f"Attempt {attempt + 1} failed: {e}")  # printed 2, 3, 4
    if attempt == max_attempts - 1:             # stopped after attempt 2
        raise
```

**What was changed:** print `attempt` directly and remove the early `raise`; the `RuntimeError` after the loop already handles "all attempts failed."

#### Bug D: `data` used outside the function

The experiment checks at the bottom used `data.get("office_color")`, but `data` is created **inside** `extract_policy`, so it does not exist outside it (`NameError`).

**What was changed:** read the values from the returned object instead, e.g. `policy.office_color`.

#### Bug E: `policy` undefined after a network error

```python
try:
    policy = extract_policy(document)
except openai.APITimeoutError:
    print("...didn't respond in time...")

print(policy)   # NameError if the try failed
```

**What was changed:** exit with a clear message instead of continuing:

```python
except openai.APITimeoutError:
    sys.exit(f"The LLM server at {BASE_URL} didn't respond in time. Is it running?")
```

#### Small cleanups

- Removed `check_week`: `Field(ge=0, le=7)` already enforces "no more than 7 days."
- Added `timeout=60.0` and `max_retries=2` to the client.
- Wrapped the prompt in `build_user_prompt(document)` so the function works for any document, not only the global one.

---

### Validators added to `Policy`

```python
class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")       # reject unexpected keys like "remote_day"

    policy_name: str = Field(min_length=1)
    remote_days: int = Field(ge=0, le=7)
    notice_period_days: int = Field(gt=0, le=10)
    manager_approval: bool
    approval_process: str | None = None
    office_color: str | None = None

    @field_validator("approval_process", "office_color", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    @field_validator("remote_days", "notice_period_days", mode="before")
    @classmethod
    def pull_number(cls, v):
        if isinstance(v, str):
            match = re.search(r"\d+", v)
            if match:
                return int(match.group())
        return v
```

**Key concepts**

- **`mode="before"`** runs on the raw value **before** Pydantic's type check. Used to clean input: `""` → `None`, `"3 days"` → `3`.
- **`mode="after"`** (the default) runs **after** the type check, on a value already guaranteed to be the right type. Used for business rules.
- **`cls`** is the class (`Policy`); it is there because of `@classmethod`. The object does not exist yet while it is being validated.
- **`v`** is the value of the field being checked. A validator attached to two fields is called once per field.
- Validators are **never called directly**. The decorator registers them, and Pydantic runs them automatically inside `Policy.model_validate(data)`.

---

### Run 6: Robust version, successful run

**Output**

```
meera@Meeras-MBP DocumentParser % python parseraddedfeatures.py

Attempt 1: raw text from the model:
{
  "policy_name": "Remote Work Policy",
  "remote_days": 2,
  "notice_period_days": 5,
  "manager_approval": false,
  "approval_process": null,
  "office_color": null
}

Structured result:
policy_name='Remote Work Policy' remote_days=2 notice_period_days=5 manager_approval=False approval_process=None office_color=None

Experiment 1: do values follow the new document?
  remote_days == 2: True
  notice_period_days == 5: True
  manager_approval is False: True

Experiment 2: new field approval_process
  value: None

Experiment 3: office_color (not in the document)
  value: None
  The model left it empty: it admitted the document doesn't say.
```

**Explanation**

All fixes work together: the JSON was extracted with `re.search`, validated against the stricter schema, and passed on attempt 1, so no retry was needed. Values match the document.

---

### Run 7: Testing the retry loop (`le=3`)

**Change**

To force a validation failure and watch the retry fire, the notice limit was temporarily tightened:

```python
notice_period_days: int = Field(gt=0, le=3, description="Days of notice required")
```

The document says 5 days, so the model's correct answer of `5` now breaks the rule.

**First attempt: no error**

The first run after the edit produced the same successful output as Run 6. If `le=3` had been in effect, `5` could not have passed, so the edit had not been saved yet when the script ran. Checking the file on disk:

```bash
grep -n "notice_period_days: int" parseraddedfeatures.py
```

```
52:    notice_period_days: int = Field(gt=0, le=3, description="Days of notice required")
```

The file was correct by the time `grep` ran, so the next run uses `le=3`.

**Expected output on the next run**

```
Attempt 1: raw text from the model:
{ ..., "notice_period_days": 5, ... }
Attempt 1 failed: 1 validation error for Policy
notice_period_days
  Input should be less than or equal to 3 ...
```

followed by attempts 2 and 3. Two possible outcomes:

- **The model keeps answering 5** → all attempts fail → `Extraction failed after 3 attempts`. The retry loop and final error handling both work.
- **The model switches to 3** to satisfy the error → validation passes, but the value **contradicts the document**.

The second outcome is an important warning: retrying with error feedback is good at fixing **formatting** mistakes, but if a validation rule is wrong, the retry can pressure the model into a **wrong answer that looks valid**. Value rules must match reality, and grounding checks (comparing values to the document) are still needed.

**Reset afterwards**

```bash
sed -i '' 's/gt=0, le=3/gt=0, le=10/' parseraddedfeatures.py
```

---

### Environment fix: missing `.venv`

```
source .venv/bin/activate
source: no such file or directory: .venv/bin/activate
```

**Why it went wrong:** `DocumentParser` had no virtual environment of its own. Earlier runs used `StructuredExtractionPipeline/.venv` (visible in the traceback paths), and in a fresh terminal no environment was active at all.

**What was changed**

```bash
python -m venv .venv
source .venv/bin/activate
pip install openai pydantic
```

Run `source .venv/bin/activate` from the `DocumentParser` folder in every new terminal; the prompt then starts with `(.venv)`.

---

### Summary of stage 2

| Problem | Cause | Fix |
|---|---|---|
| `No module named 'DocumentParser'` | auto-import used workspace-root path | `from config import ...` |
| `'str' object has no attribute 'group'` | `re.sub` returns a string | use `re.search` to get a match object |
| Unrelated imports (`email`, `pyexpat`, `urllib`) | VS Code auto-import | deleted |
| Retries sent the same prompt | new `messages` list built on every call | build list once, pass it every attempt |
| Wrong attempt numbers / early stop | `range(1, n+1)` plus `+ 1` and `n - 1` | print `attempt`, remove early `raise` |
| `data` undefined at the bottom | local variable inside the function | use `policy.<field>` |
| `policy` undefined after network error | script continued after `except` | `sys.exit(...)` with a clear message |
| `le=3` test showed no error | edit not saved before running | save, verify with `grep`, rerun |
| No `.venv` in project | borrowed another project's environment | created `DocumentParser/.venv` |

---

## 8. Refactor: splitting into modules, grounding, logging, evaluation

> Sections 1–7 describe the project as it was at each stage. From this section on, the code is split into modules. See `README.md` for the current structure.

### Why split the file

`parseraddedfeatures.py` had grown to hold the schema, the prompt, the LLM call, parsing, retries, error handling, and the experiments. A second script (`evaluate.py`) needed the same `extract_policy` function, and copying it would mean fixing every bug twice. The rule of thumb: keep **data**, **definitions**, **logic**, and **scripts you run** in separate files.

### New layout

```
DocumentParser/
├── config.py                  # settings from environment variables
├── schemas.py                 # Policy, Evidence, PolicyWithEvidence
├── extractor.py               # prompt, LLM call, JSON parsing, retries
├── evidence.py                # check_grounding
├── logging_setup.py           # logging config, called once by each script
├── parseraddedfeatures.py     # main script: one document
├── evaluate.py                # scores the pipeline on test_cases.json
├── test_cases.json            # documents with known answers
├── parser.py                  # first version (reference)
└── parserwithaddedconstraints.py  # second version (reference)
```

| Moved from `parseraddedfeatures.py` | To |
|---|---|
| `Policy` class and validators | `schemas.py` |
| `client`, prompts, `extract_json`, `extract_policy` | `extractor.py` |
| `logging.basicConfig(...)` | `logging_setup.py` |

`parseraddedfeatures.py` now only runs the pipeline on one document, handles network errors, runs the grounding check, and prints the experiment results.

---

### Bugs found while splitting

#### Bug 1: `extractor.py` contained only snippets

```python
import logging
log = logging.getLogger(__name__)

# inside extract_policy
log.info("Calling model=%s (attempt %d)", MODEL, attempt)
log.debug("Raw answer: %s", raw_answer)
log.warning("Attempt %d failed: %s", attempt, e)

# after grounding
for p in problems:
    log.warning("Grounding: %s", p)
```

**Why it went wrong:** these were example lines meant to go *inside* functions. At the top level of a file, `MODEL`, `attempt`, `raw_answer`, `e`, and `problems` don't exist, so importing `extractor.py` would crash with `NameError`.

**What was changed:** `extractor.py` now holds the real `extract_policy` function, with these log calls in the places where those variables exist.

#### Bug 2: `evidence.py` imported from the main script

```python
from parseraddedfeatures import Policy
```

**Why it went wrong:** importing a file runs all of its top-level code. `parseraddedfeatures.py` calls the model and prints results at the top level, so importing `Policy` from it would run a full extraction every time `evidence.py` was imported.

**What was changed:** `Policy` moved to `schemas.py`, a file with only class definitions, so importing it has no side effects. `evidence.py` now imports from there:

```python
from schemas import PolicyWithEvidence
```

**Rule:** never import from a script you run. Import from modules that only *define* things.

#### Bug 3: stray logging lines at the end of scripts

```python
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("parser")

log.info("Calling model=%s at %s", MODEL, BASE_URL)
log.warning("Attempt %d failed: %s", attempt, e)
```

These were at the bottom of both `parseraddedfeatures.py` and `evidence.py`.

**Why it went wrong:** `attempt` and `e` only exist inside the retry loop in `extract_policy`. At the end of the script they are undefined, so the script crashed with `NameError` right after printing its results.

**What was changed:** removed. The log calls now live inside `extract_policy`.

#### Bug 4: `evaluate.py` couldn't find `test_cases.json`

The file had been saved in a `check_grounding/` folder, but `evaluate.py` opened `test_cases.json` from the current folder.

**What was changed:** moved `test_cases.json` to the project root. `evaluate.py` now builds the path from its own location, so it works from any folder:

```python
TEST_FILE = Path(__file__).parent / "test_cases.json"
```

#### Bug 5: `parser.py` parsed the raw answer before cleaning it

```python
data = json.loads(raw_answer)          # crashes on ```json fences or <think> blocks
policy = Policy.model_validate(data)

cleaned = re.sub(...)                  # cleanup never gets a chance to run
data = json.loads(cleaned)
```

**What was changed:** removed the first two lines in `parser.py` and `parserwithaddedconstraints.py`, so only the cleaned text is parsed.

---

### Grounding: checking answers against the document

Validation proves an answer has the right **shape**. Grounding checks that it is **backed by the document**. The model is asked for the exact supporting sentence for each value:

```
- "evidence": an object with the keys "remote_days", "notice_period_days" and
  "manager_approval", each set to the exact sentence copied from the document
  that supports that value
```

```python
# schemas.py
class Evidence(BaseModel):
    remote_days: str
    notice_period_days: str
    manager_approval: str

class PolicyWithEvidence(Policy):
    evidence: Evidence
```

```python
# evidence.py
def _norm(text: str) -> str:
    return " ".join(text.lower().split()).rstrip(".")

def check_grounding(result: PolicyWithEvidence, document: str) -> list[str]:
    problems = []
    doc = _norm(document)

    for field, quote in result.evidence.model_dump().items():
        if _norm(quote) not in doc:
            problems.append(f"{field}: quote not found in document -> {quote!r}")

    for field in ("remote_days", "notice_period_days"):
        value = str(getattr(result, field))
        if value not in getattr(result.evidence, field):
            problems.append(f"{field}: value {value} not in its quote (check manually)")

    for p in problems:
        log.warning("Grounding: %s", p)
    return problems
```

**Changes from the first version of `check_grounding`:**

| Problem in first version | Fix |
|---|---|
| The prompt never asked for evidence, so there was nothing to check | added `"evidence"` to the prompt and validated with `PolicyWithEvidence` |
| Exact matching flagged correct quotes with a missing period or different spacing | `_norm` lowercases, collapses whitespace, and drops a trailing period on both sides |
| Only `remote_days` was compared with its quote | both number fields are checked |
| A number written as a word ("two") was treated as an error | reported as "check manually", a warning rather than proof |

Grounding problems are **logged and reported**, not raised as errors. A flagged result needs human review, not a crash.

---

### Logging: configured once, used everywhere

```python
# logging_setup.py
def setup_logging() -> None:
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler("parser.log")],
    )
    for noisy in ("httpx", "httpcore", "httpx2", "httpcore2", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
```

- **Modules** (`extractor.py`, `evidence.py`) create a logger with `logging.getLogger(__name__)` and never call `basicConfig`.
- **Scripts you run** (`parseraddedfeatures.py`, `evaluate.py`) call `setup_logging()` once at the top.
- `%(name)s` shows which module wrote each line (`extractor`, `evidence`).
- Logs go to the terminal and to `parser.log`, which is excluded from git.
- `LOG_LEVEL=DEBUG` also shows the model's raw answers.
- `print` is kept for final results. Logging is for what happened along the way.

**Small fix:** the installed OpenAI library logs through `httpx2`, not `httpx`, so its request lines still appeared in the first run (see below). `httpx2` and `httpcore2` were added to the quiet list.

---

### Schema changes

```python
remote_days: int = Field(ge=0, le=7)          # was gt=0: a policy can allow 0 remote days
notice_period_days: int = Field(ge=0, le=30)  # was le=10: too tight for real policies
```

`le=10` was the same kind of rule as the `le=3` retry test in Run 7: a limit that contradicts real documents can push the model into a wrong answer. `pull_number` also converts number words (`"two"` → `2`).

### `.gitignore`

The project is a git repository and `.env` holds real API keys. `.gitignore` now excludes them:

```
.env
.venv/
__pycache__/
parser.log
Claude outputs/
```

---

### Run 8: First evaluation on the real model

**Test cases** (`test_cases.json`)

| Name | Document wording | Expected |
|---|---|---|
| original policy | "up to 3 days per week", "at least 2 days in advance", "must have manager approval" | 3, 2, `true` |
| no approval needed | "up to 2 days per week", "at least 5 days in advance", "do not need manager approval" | 2, 5, `false` |
| numbers as words | "two days a week", "Give one week's notice", "Approval from your manager is required" | 2, 7, `true` |

The third case is deliberately tricky: numbers are written as words, and the notice period is given in **weeks** while the field asks for **days**.

**Output**

```
python evaluate.py
2026-11-04 11:50:50,606 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 11:50:52,029 INFO httpx2: HTTP Request: POST http://localhost:11434/v1/chat/completions "HTTP/1.1 200 OK"
2026-11-04 11:50:52,038 INFO evidence: Grounding: all quotes found in the document
2026-11-04 11:50:52,038 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 11:50:52,640 INFO httpx2: HTTP Request: POST http://localhost:11434/v1/chat/completions "HTTP/1.1 200 OK"
2026-11-04 11:50:52,641 INFO evidence: Grounding: all quotes found in the document
2026-11-04 11:50:52,641 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 11:50:53,193 INFO httpx2: HTTP Request: POST http://localhost:11434/v1/chat/completions "HTTP/1.1 200 OK"
[numbers as words] MISMATCH notice_period_days: expected 7, got 1
2026-11-04 11:50:53,194 WARNING evidence: Grounding: remote_days: value 2 not in its quote (check manually)
2026-11-04 11:50:53,195 WARNING evidence: Grounding: notice_period_days: value 1 not in its quote (check manually)
[numbers as words] GROUNDING remote_days: value 2 not in its quote (check manually)
[numbers as words] GROUNDING notice_period_days: value 1 not in its quote (check manually)

Model: qwen2.5:1.5b-instruct-q4_K_M
Cases: 3 (failed to extract: 0)
Field accuracy: 8/9 = 89%
Grounding warnings: 2
```

**Explanation**

- **Cases 1 and 2 are fully correct.** Every value matches, every quote was found in the document, and each passed on attempt 1, even with the longer prompt that asks for evidence.
- **Case 3: `remote_days` is correct.** The model turned "two days a week" into `2`. The grounding warning is expected, because the quote contains the word "two", not the digit "2". This is why the number check is a warning rather than an error.
- **Case 3: `notice_period_days` is wrong (1 instead of 7).** "One week's notice" means 7 days, but the result was 1. The units were lost: weeks were never converted to days. There are two possible causes:
  - the model answered `1`, counting "one week" as one unit, or
  - the model answered the text `"one week"`, and the `pull_number` validator converted the word "one" into `1` without accounting for the unit.
- **The grounding check caught the mistake independently.** Even without the expected answer, the warning "value 1 not in its quote" flagged this field for review. That is what grounding is for: catching wrong values when there's no answer key.
- **`failed to extract: 0`** means every case produced valid JSON that passed the schema, so the retry loop was not needed.
- **Accuracy 89%** comes from one wrong field out of nine. One wrong field in a three-case test is a large share. A bigger test set gives a more reliable number.

**Next step for this mismatch:** rerun with `LOG_LEVEL=DEBUG python evaluate.py` and check the raw answer for case 3.
- If `notice_period_days` is `"one week"`, update `pull_number` to convert units (weeks × 7).
- If it is `1`, it is a model error. Make the prompt explicit ("number of days; convert weeks to days") and compare with `llama3.2:latest`.

---

### Run 9: Debugging the mismatch with `LOG_LEVEL=DEBUG`

**Command**

```bash
LOG_LEVEL=DEBUG python evaluate.py
```

**Raw answer for the "numbers as words" case**

```
2026-11-04 11:53:19,329 DEBUG extractor: Raw answer:
{
  "policy_name": "Remote Work Policy",
  "remote_days": 2,
  "notice_period_days": 1,
  "manager_approval": true,
  "approval_process": null,
  "office_color": null,
  "evidence": {
    "remote_days": "Staff may work from home two days a week.",
    "notice_period_days": "Give one week's notice.",
    "manager_approval": "Approval from your manager is required."
  }
}
[numbers as words] MISMATCH notice_period_days: expected 7, got 1
```

The other two cases returned the same correct answers as Run 8, with all quotes grounded.

**Explanation**

- The model returned the **number** `1`, not the text `"one week"`. The `pull_number` validator only changes strings, so it was not involved. This is a **model error**.
- The evidence quote is correct ("Give one week's notice."). The model **found the right sentence** but **did the unit conversion wrong**. It extracted the number it saw ("one") and ignored the unit ("week").
- This is a typical failure for a small model: locating text is easy, but reasoning about it (units, arithmetic) is harder.
- `remote_days` was also given as a word ("two") and the model converted it correctly, so number words alone are not the problem. The **unit change** (weeks → days) is.
- DEBUG logging made the diagnosis possible. Without the raw answer, there was no way to tell a model error from a validator bug.

**Possible fixes** (fix 1 was applied in Run 10)

1. **Make the prompt explicit about units:**

   ```
   - "notice_period_days": how many days in advance a request must be submitted,
     as a number of days (convert weeks to days: 1 week = 7 days)
   ```

2. **Try a larger model** such as `llama3.2:latest` and compare accuracy with `evaluate.py`.
3. **Add more unit test cases** ("two weeks", "48 hours") to check whether a fix generalizes.

---

### Run 10: Prompt fix for units

**Change** in `build_user_prompt` (`extractor.py`):

```
# before
- "notice_period_days": how many days in advance a request must be submitted (number)

# after
- "notice_period_days": how many days in advance a request must be submitted, as a number of days (convert weeks to days: 1 week = 7 days)
```

**Output**

```
python evaluate.py
2026-11-04 11:55:12,469 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 11:55:13,129 INFO evidence: Grounding: all quotes found in the document
2026-11-04 11:55:13,129 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 11:55:13,732 INFO evidence: Grounding: all quotes found in the document
2026-11-04 11:55:13,732 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 11:55:14,286 WARNING evidence: Grounding: remote_days: value 2 not in its quote (check manually)
2026-11-04 11:55:14,286 WARNING evidence: Grounding: notice_period_days: value 7 not in its quote (check manually)
[numbers as words] GROUNDING remote_days: value 2 not in its quote (check manually)
[numbers as words] GROUNDING notice_period_days: value 7 not in its quote (check manually)

Model: qwen2.5:1.5b-instruct-q4_K_M
Cases: 3 (failed to extract: 0)
Field accuracy: 9/9 = 100%
Grounding warnings: 2
```

**Explanation**

- **Accuracy went from 89% to 100%.** The model now converts "one week's notice" to `7`. One sentence in the prompt telling it the unit and the conversion fixed the error.
- **This is the evaluation loop working:** the test set exposed a failure, DEBUG logging showed the cause (Run 9), a targeted prompt change fixed it, and rerunning the same test set confirmed the fix without breaking the other cases.
- **The `httpx2` lines are gone**, so the logging fix is now in effect.
- **The two grounding warnings are expected, not errors.** The quotes contain "two" and "one week", not the digits 2 and 7. The check flags them for a human to confirm, and here both values are correct.
- **Caution: 100% on 3 cases is a small sample.** The prompt now names the week-to-day conversion explicitly, so this case tests the instruction directly. Cases the prompt doesn't spell out ("two weeks", "48 hours", "a fortnight") would show whether the fix generalizes.

---

### Run 11: A missing fact, and a misleading 100%

**Change**

Added a fourth test case where the document says nothing about notice:

```json
{
  "name": "missing notice period",
  "document": "Remote Work Policy\n\nEmployees can work remotely up to 3 days per week.\nManager approval is required.",
  "expected": {"remote_days": 3, "manager_approval": true}
}
```

**Output**

```
python evaluate.py
2026-11-04 12:07:50,367 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:07:51,540 INFO evidence: Grounding: all quotes found in the document
2026-11-04 12:07:51,540 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:07:52,147 INFO evidence: Grounding: all quotes found in the document
2026-11-04 12:07:52,147 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:07:52,702 WARNING evidence: Grounding: remote_days: value 2 not in its quote (check manually)
2026-11-04 12:07:52,702 WARNING evidence: Grounding: notice_period_days: value 7 not in its quote (check manually)
[numbers as words] GROUNDING remote_days: value 2 not in its quote (check manually)
[numbers as words] GROUNDING notice_period_days: value 7 not in its quote (check manually)
2026-11-04 12:07:52,702 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:07:53,252 WARNING evidence: Grounding: notice_period_days: value 0 not in its quote (check manually)
[missing notice period] GROUNDING notice_period_days: value 0 not in its quote (check manually)

Model: qwen2.5:1.5b-instruct-q4_K_M
Cases: 4 (failed to extract: 0)
Field accuracy: 11/11 = 100%
Grounding warnings: 3
```

**Explanation**

- **The model invented a value.** The document never mentions notice, but the model returned `notice_period_days: 0`. That is a hallucination: "0" means "no notice needed", which the document doesn't say either.
- **The schema forced it.** `notice_period_days` is a required `int`, so `null` would fail validation. With no honest option, the model made one up. This is the same lesson as `office_color` in Run 4.
- **Accuracy still showed 100%.** `expected` for this case lists only `remote_days` and `manager_approval`, and `evaluate.py` only scores fields listed in `expected`. Nothing graded the invented `0`.
- **Grounding caught what scoring missed.** The warning "value 0 not in its quote" flagged it. However, the quote-existence check **passed**, meaning the model quoted a real sentence from the document to "support" a notice period that isn't there. This is the wrong-sentence gap described in the grounding tests below.

**Lesson:** a perfect accuracy score only covers what the test set checks. Grounding checks are the safety net for everything else.

---

### Trying (and reverting) an optional notice period

**What was tried**

Allow the honest answer, "the document doesn't say":

```python
# schemas.py
notice_period_days: int | None = Field(default=None, ge=0, le=30)
```

```
# extractor.py prompt
... (convert weeks to days: 1 week = 7 days)(number, or null if the document doesn't say)
```

```json
"expected": {"remote_days": 3, "notice_period_days": null, "manager_approval": true}
```

**Why it needed more changes than expected**

Making one field optional rippled through the pipeline:

| Part | Problem once the value can be null | Change made |
|---|---|---|
| `Evidence` | the quote was still a required `str`, so an honest "no value, no quote" answer failed validation | `notice_period_days: str \| None = None` |
| `check_grounding` | `_norm(None)` raises `AttributeError` | skip `None`; flag "value with no quote" and "quote with no value" |
| Evidence prompt | the model only knew the value could be null, not the quote | "(null if the document doesn't say)" |
| `pull_number` | text like "not specified" failed validation | return `None` when no number is found |

**Decision: reverted**

`notice_period_days` went back to a required `int`, the "or null" wording was removed from its prompt line (the unit conversion stays), and `"notice_period_days": null` was removed from the test case's `expected`. The case stays in the test set: it can't be scored on notice, but it still tests whether grounding catches an invented value.

The supporting changes stay because they are harmless with the required field: `Evidence.notice_period_days` is optional, `check_grounding` handles `None`, and the evidence prompt allows null quotes. Two unit tests that built answers with `notice_period_days=None` were deleted, since that value is no longer valid.

---

### Unit tests for the grounding check (`test_grounding.py`)

`check_grounding` can be tested **without the LLM**: each test builds the model's answer by hand, including deliberately bad answers, and checks what gets flagged. The tests are fast, free, and give the same result on every run.

| Test | Fake answer | Expected result |
|---|---|---|
| `test_correct_answer_has_no_problems` | real quotes, correct values | no problems |
| `test_quote_with_different_case_spacing_and_no_period_passes` | lowercase, extra spaces, no period | no problems |
| `test_invented_quote_is_flagged` | "Requests need 5 days notice." | quote not found |
| `test_wrong_value_with_real_quote_is_flagged` | `remote_days=3` with the real "2 days" quote | value not in quote |
| `test_number_as_word_gives_check_manually_warning` | "two days a week" | "check manually" warning |
| `test_quote_from_wrong_sentence_is_not_caught` | `manager_approval` backed by the remote-days sentence | **not caught** (known gap) |
| `test_value_without_quote_is_flagged` | `notice_period_days=0` with no quote | "value 0 has no supporting quote" |

**Output**

```
pytest -q test_grounding.py
.......                                                                  [100%]
7 passed in 0.04s
```

**The known gap.** `check_grounding` confirms that a quote **exists** in the document, not that it is the **right** sentence for that field. Run 11 showed this happening for real. The test asserts the current behavior, so if the checker is improved later, the test will fail as a reminder to update it.

**Unit tests vs. evaluation**

- `test_grounding.py` tests **our code**: does the checker catch the mistakes we designed?
- `evaluate.py` tests **the model**: which mistakes does it actually make?

Both are needed.

---

### Run 12: Final verification after the revert

**Output**

```
pytest -q test_grounding.py
.......                                                                  [100%]
7 passed in 0.04s

python evaluate.py
2026-11-04 12:40:53,291 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:40:54,448 INFO evidence: Grounding: all quotes found in the document
2026-11-04 12:40:54,449 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:40:55,051 INFO evidence: Grounding: all quotes found in the document
2026-11-04 12:40:55,052 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:40:55,606 WARNING evidence: Grounding: remote_days: value 2 not in its quote (check manually)
2026-11-04 12:40:55,606 WARNING evidence: Grounding: notice_period_days: value 7 not in its quote (check manually)
[numbers as words] GROUNDING remote_days: value 2 not in its quote (check manually)
[numbers as words] GROUNDING notice_period_days: value 7 not in its quote (check manually)
2026-11-04 12:40:55,606 INFO extractor: Calling model=qwen2.5:1.5b-instruct-q4_K_M at http://localhost:11434/v1 (attempt 1)
2026-11-04 12:40:56,151 WARNING evidence: Grounding: notice_period_days: value 0 not in its quote (check manually)
[missing notice period] GROUNDING notice_period_days: value 0 not in its quote (check manually)

Model: qwen2.5:1.5b-instruct-q4_K_M
Cases: 4 (failed to extract: 0)
Field accuracy: 11/11 = 100%
Grounding warnings: 3
```

**Explanation**

- **Unit tests and code agree:** all 7 grounding tests pass with the reverted schema.
- **Results match Run 11:** with `temperature=0` and the same prompt and schema, the model gives the same answers. The supporting changes (optional evidence quote, `None` handling in `check_grounding`) did not change behavior.
- **Of the 3 grounding warnings, 2 are expected and 1 is real:**
  - `numbers as words` (2 warnings): the values are correct, but the quotes use words ("two", "one week") instead of digits.
  - `missing notice period` (1 warning): a real hallucination, the invented `0`, which accuracy scoring cannot see.

---

### Summary of stage 3

| Problem | Cause | Fix |
|---|---|---|
| `extractor.py` crashed on import | example log lines pasted at top level | real `extract_policy` with logging inside it |
| Importing `evidence.py` ran the whole pipeline | imported `Policy` from a script | `Policy` moved to `schemas.py` |
| `NameError` at the end of scripts | `attempt` / `e` used outside their function | removed stray lines |
| `test_cases.json` not found | saved in a subfolder | moved to root, path built from `__file__` |
| Cleanup in `parser.py` never ran | `json.loads(raw_answer)` before cleaning | removed the early parse |
| Correct quotes flagged as missing | exact string matching | normalize case, spacing, trailing period |
| `httpx2` log lines still shown | library uses a different logger name | quieted `httpx2` / `httpcore2` |
| "One week's notice" extracted as 1 | model ignored the unit (confirmed in Run 9's raw answer) | prompt states the unit and conversion; accuracy 89% → 100% (Run 10) |
| Model invented `notice_period_days: 0` for a missing fact | required `int` left no honest answer | grounding flags it; case scored only on stated fields (Run 11) |
| Accuracy showed 100% despite the invented value | `expected` didn't include the field | documented; grounding is the safety net |
| Making notice optional broke validation and grounding | evidence quote required, checker crashed on `None` | supporting fixes kept; optional field reverted |
