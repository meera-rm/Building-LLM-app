# LLM Document Parser

A small Python pipeline that reads a company policy document, asks an LLM to extract specific facts as JSON, and validates the answer with Pydantic, so the program gets typed, checked data instead of free text.

```
Document → Prompt → LLM API call → JSON response → Pydantic validation → Python object
```

Built as a learning project to understand how LLM applications work end to end, starting from an AI engineering course exercise  and extending it into a more robust version with retries, stricter validation.

## Features

- **Structured extraction:** pulls `policy_name`, `remote_days`, `notice_period_days`, `manager_approval`, and optional fields from plain text.
- **Schema validation:** Pydantic model with value limits (`remote_days` between 0 and 7), rejection of unexpected keys, and validators that normalize messy input (`""` → `None`, `"3 days"` → `3`).
- **Defensive JSON parsing:** extracts the JSON object even when the model adds `<think>` blocks, code fences, or extra text.
- **Retry with feedback:** when parsing or validation fails, the error is sent back to the model so it can correct its answer (up to 3 attempts).
- **Network error handling:** client timeout and retries, with clear messages for timeouts and connection failures.
- **Swappable model backend:** runs against a local Ollama model, the class server, or any OpenAI-compatible API by changing environment variables.

## Project structure

```
DocumentParser/
├── config.py                         # model and server settings, read from environment variables
├── schemas.py                        # Pydantic models: Policy, Evidence, PolicyWithEvidence
├── extractor.py                      # prompt, LLM call, JSON parsing, retries with error feedback
├── evidence.py                       # grounding check: are the quotes really in the document?
├── logging_setup.py                  # logging config (console + parser.log)
├── parseraddedfeatures.py            # main script: extract and check one document
├── evaluate.py                       # scores the pipeline on test_cases.json
├── test_cases.json                   # documents with known correct answers
├── test_grounding.py                 # unit tests for the grounding check (no LLM needed)
├── parser.py                         # first version (kept for reference)
├── parserwithaddedconstraints.py     # second version (kept for reference)
├── docs/
│   └── LLM_Document_Parser_Build_Log.md  # full build log: every run, output, error, and fix
└── README.md
```

## Requirements

- Python 3.12
- [Ollama](https://ollama.com) (for running a model locally)
- Python packages: `openai`, `pydantic`

## Setup

```bash
git clone <repo-url>
cd DocumentParser

python -m venv .venv
source .venv/bin/activate
pip install openai pydantic pytest
```

Download a local model with Ollama:

```bash
ollama pull qwen2.5:1.5b-instruct-q4_K_M
```

Check that the Ollama server is running:

```bash
curl http://localhost:11434/v1/models
```

## Usage

Extract from one document:

```bash
python parseraddedfeatures.py
```

Score the pipeline on all test cases:

```bash
python evaluate.py
```

Run the unit tests for the grounding check (no model needed):

```bash
pytest -q test_grounding.py
```

See the raw model answers too:

```bash
LOG_LEVEL=DEBUG python parseraddedfeatures.py
```

Example output:

```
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
```

## Configuration

Settings come from environment variables, with local Ollama defaults in `config.py`:

| Variable | Default | Purpose |
|---|---|---|
| `LLM_BASE_URL` | `http://localhost:11434/v1` | API server address |
| `LLM_API_KEY` | `ollama` | API key (Ollama ignores it) |
| `LLM_MODEL` | `qwen2.5:1.5b-instruct-q4_K_M` | model name |

Switch models without editing code:

```bash
LLM_MODEL="llama3.2:latest" python parseraddedfeatures.py
```

Use any OpenAI-compatible server:

```bash
LLM_BASE_URL="https://api.openai.com/v1" LLM_API_KEY="$OPENAI_API_KEY" LLM_MODEL="<model-name>" python parseraddedfeatures.py
```

Never commit real API keys. Keep them in environment variables or a `.env` file listed in `.gitignore`.

## Key findings

Experiments run during the build (details in the [build log](docs/LLM_Document_Parser_Build_Log.md)):

- **Structure is not truth.** Pydantic guarantees the shape of an answer, not that it is correct or present in the document.
- **Prompt wording changes how the model says "I don't know."** The same missing fact came back as `null` when the prompt allowed it, and as `""` when the prompt demanded text.
- **Required fields for missing information are risky.** They either crash the pipeline with a `ValidationError` or reward the model for producing something empty or invented that still passes.
- **Retries need the error in the conversation.** Resending the same prompt with `temperature=0` produces the same wrong answer; the model only corrects itself when it sees its previous answer and the error.
- **A perfect accuracy score can hide a hallucination.** When a test case's `expected` doesn't cover a field, an invented value in that field is never graded. Grounding checks catch what scoring misses.
- **Wrong validation rules can push a model into wrong answers.** Retry feedback fixes formatting well, but a rule that contradicts the document can pressure the model into changing a correct value.

## Next steps

- Grounding checks: ask the model for the supporting sentence for each fact and verify it appears in the document.
- Compare `qwen2.5:1.5b` and `llama3.2` on the hallucination test (`office_color`).

## Using the result safely

`manager_approval` can be `true`, `false`, or `null`. `null` means the document doesn't say. Code that makes decisions from this result must never treat `null` as permission. Check `policy.approval_state` instead: only `"not_required"` may be approved automatically, and `"unknown"` goes to a person. The approval example is in a separate project, `approval-workflow-example`.

## Tech stack

Python · OpenAI Python SDK · Pydantic v2 · Ollama · Qwen 2.5
