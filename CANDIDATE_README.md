# Candidate Guide

This repo models a small quant-research drafting system.

You will find:

- a YAML-based execution runtime
- a handwritten LLM planning loop
- a minimal generic tool layer
- runtime steps that are intentionally unfinished

## Start Here

Read these in order:

1. `TASKS.md`
2. `examples/momentum_pipeline.yaml`
3. `test.py`
4. `tests/public/cases`

## Useful Commands

Run these commands from the parent directory that contains `quant_react_interview/`:

```bash
python -m quant_react_interview.tests.run_tests
```

After you configure your model access variables, you can run:

```bash
python -m quant_react_interview.test
```

Suggested environment variables:

```bash
export OPENAI_API_KEY="your_api_key"
export OPENAI_BASE_URL="https://your-compatible-endpoint/v1"
export REACT_MODEL="deepseek-chat"
```

## What To Expect

The starter repository is not supposed to be fully polished.

Some parts are deliberately weak so you can improve them:

- the planner loop needs better recovery behavior
- the generic tool surface needs better guidance for config-heavy tool calls
- some runtime nodes are still mocks and should be replaced with real integrations

The public baseline test should report one passing case and one failing mock case before you start implementing the missing pieces.
