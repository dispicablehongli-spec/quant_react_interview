# Quant Research Drafting Interview

`quant_react_interview` is a standalone take-home repo built around a small research-planning runtime.

The codebase has two distinct layers:

- a step executor that runs YAML research plans
- a handwritten LLM planner that assembles those plans through tool calls

The starter version is intentionally incomplete. Some behavior is real, some is fragile, and a few integrations are still placeholders on purpose.

## What This Repo Is For

This project is meant to evaluate how a candidate works across:

- handwritten LLM-agent control loops
- generic tool-call design
- runtime integration work
- code reading and incremental improvement in an unfamiliar repo

## Repository Landmarks

- `TASKS.md`: interview requirements
- `CANDIDATE_README.md`: short candidate-oriented starting guide
- `test.py`: manual planner-to-runtime smoke script
- `tests/run_tests.py`: lightweight regression runner
- `examples/momentum_pipeline.yaml`: example runtime plan

## Project Shape

The planner side lives under `agent/` and stays intentionally minimal:

- a handwritten loop
- a small generic tool surface
- step metadata used to help tool calling

The runtime side lives under `engine/`:

- DSL/spec parsing
- execution state tracking
- runtime registry
- step implementations

## Running Locally

```
python -m venv venv
source venv/bin/activate
./venv/bin/python3 -m pip install --upgrade pip
./venv/bin/python3 -m pip install -r requirements.txt
```

## Recommended Run Commands

Run these commands from the parent directory that contains `quant_react_interview/`:

```bash
python -m quant_react_interview.tests.run_tests
python -m quant_react_interview.test
```

## API Configuration

If you want to exercise real API-backed behavior, export compatible model access variables before running `test.py`:

```bash
export OPENAI_API_KEY="your_api_key"
export OPENAI_BASE_URL="https://your-compatible-endpoint/v1"
export REACT_MODEL="deepseek-chat"
```

`tests.run_tests` is the baseline starter check. It should pass the manual case and fail the `data.market_bars` mock case until you implement that interview task.
