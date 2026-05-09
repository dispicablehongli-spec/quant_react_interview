import json
import os
from typing import Any, Dict, List, Optional, Tuple

from openai import AsyncOpenAI

from ..engine.core.builder import PipelineBuilder
from .tools import bind_builder, execute_tool, get_tool_specs

SYSTEM_PROMPT = """You operate a draft builder for quant research plans.

Available actions:
- add_step
- update_step
- connect_steps
- get_catalog
- get_details
- get_pipeline

Operating rules:
- Build the plan through tool calls, not plain-text answers.
- `add_step` and `update_step` evaluate a step immediately and return either output or an error.
- Use catalog inspection before guessing a config shape.
- If a tool reports an error, repair the affected step instead of abandoning the draft.
- Only call `get_pipeline` after the draft contains a coherent ordered path.

For a simple momentum-ranking request, a sensible draft usually includes:
trigger.manual -> data.market_bars -> factor.momentum -> factor.rank -> research_chat
"""

_MAX_EMPTY_REPLIES = 3
_LAST_CHANCE_GAP = 2


class ReactLoopAgent:
    def __init__(self, builder: Optional[PipelineBuilder] = None):
        self.builder = builder or PipelineBuilder()
        bind_builder(self.builder)
        self.client = AsyncOpenAI(
            api_key=os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("OPENAI_BASE_URL"),
        )
        self.model = os.getenv("REACT_MODEL", "gpt-4o-mini")
        self.max_iters = 12

    async def run(self, prompt: str) -> Dict[str, Any]:
        coordinator = _LoopCoordinator(
            client=self.client,
            model=self.model,
            prompt=prompt,
            iteration_limit=self.max_iters,
        )
        transcript, stop_reason = await coordinator.run()
        return {
            "pipeline": self.builder.get_pipeline(),
            "messages": transcript,
            "stop_reason": stop_reason,
        }


class _LoopCoordinator:
    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        prompt: str,
        iteration_limit: int,
    ) -> None:
        self.client = client
        self.model = model
        self.iteration_limit = iteration_limit
        self.messages: List[Dict[str, Any]] = self._starting_transcript(prompt)
        self._tool_specs = get_tool_specs()
        self._consecutive_empty = 0
        self._consecutive_failures = 0
        self._last_chance_injected = False

    async def run(self) -> Tuple[List[Dict[str, Any]], str]:
        turn_count = 0
        stop_reason = "limit"
        while turn_count < self.iteration_limit:
            turn_count += 1
            self._maybe_inject_last_chance(turn_count)

            reply = await self._next_model_message()
            self.messages.append(self._format_assistant_turn(reply))

            if not reply.tool_calls:
                self._consecutive_empty += 1
                if self._consecutive_empty >= _MAX_EMPTY_REPLIES:
                    stop_reason = "stalled"
                    break
                self.messages.append(self._nudge_message())
                continue

            self._consecutive_empty = 0

            outcome = await self._apply_requested_actions(reply.tool_calls)
            if outcome.exported:
                stop_reason = "done"
                break
            if outcome.failures:
                self._consecutive_failures += 1
                self.messages.append(self._repair_message(outcome.failures))
            else:
                self._consecutive_failures = 0

        return self.messages, stop_reason

    async def _next_model_message(self) -> Any:
        completion = await self.client.chat.completions.create(
            model=self.model,
            messages=self.messages,
            tools=self._tool_specs,
            tool_choice="auto",
            temperature=0,
        )
        return completion.choices[0].message

    async def _apply_requested_actions(self, tool_calls: List[Any]) -> "_ToolBatchOutcome":
        outcome = _ToolBatchOutcome()
        for tool_call in tool_calls:
            tool_message, parsed_result = await self._run_one_tool(tool_call)
            self.messages.append(tool_message)
            tool_name = tool_call.function.name
            success = bool(parsed_result.get("success"))
            if not success:
                outcome.failures.append(
                    {
                        "tool": tool_name,
                        "step_id": parsed_result.get("step_id"),
                        "stage": parsed_result.get("stage"),
                        "error": parsed_result.get("error", "unknown error"),
                    }
                )
                continue
            if tool_name == "get_pipeline":
                outcome.exported = True
        return outcome

    async def _run_one_tool(self, tool_call: Any) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        raw_arguments = tool_call.function.arguments or "{}"
        try:
            parsed_arguments = json.loads(raw_arguments)
        except json.JSONDecodeError as exc:
            error_payload = {
                "success": False,
                "error": "Invalid JSON arguments: {0}".format(exc),
                "stage": "tooling",
            }
            return self._tool_envelope(tool_call, error_payload), error_payload
        result = await execute_tool(tool_call.function.name, parsed_arguments)
        return self._tool_envelope(tool_call, result), result

    def _tool_envelope(self, tool_call: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "role": "tool",
            "tool_call_id": tool_call.id,
            "name": tool_call.function.name,
            "content": json.dumps(payload, ensure_ascii=True),
        }

    def _starting_transcript(self, prompt: str) -> List[Dict[str, Any]]:
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

    def _format_assistant_turn(self, message: Any) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "role": "assistant",
            "content": message.content or "",
        }
        if message.tool_calls:
            payload["tool_calls"] = [self._encode_tool_call(tool_call) for tool_call in message.tool_calls]
        return payload

    def _encode_tool_call(self, tool_call: Any) -> Dict[str, Any]:
        return {
            "id": tool_call.id,
            "type": "function",
            "function": {
                "name": tool_call.function.name,
                "arguments": tool_call.function.arguments,
            },
        }

    def _nudge_message(self) -> Dict[str, str]:
        return {
            "role": "user",
            "content": (
                "Continue through tool use. Inspect, repair, or extend the draft, "
                "and only finish after exporting it with get_pipeline."
            ),
        }

    def _repair_message(self, failures: List[Dict[str, Any]]) -> Dict[str, str]:
        details = "; ".join(self._format_failure(item) for item in failures)
        return {
            "role": "user",
            "content": (
                "The previous tool call(s) reported errors: {0}. "
                "Use get_details to recheck the step shape, then call update_step "
                "(for an existing step_id) or add_step with a corrected config. "
                "Do not abandon the draft."
            ).format(details),
        }

    def _format_failure(self, failure: Dict[str, Any]) -> str:
        parts = [failure.get("tool", "tool")]
        if failure.get("step_id"):
            parts.append("step_id={0}".format(failure["step_id"]))
        if failure.get("stage"):
            parts.append("stage={0}".format(failure["stage"]))
        parts.append("error={0}".format(failure.get("error", "unknown")))
        return " ".join(parts)

    def _maybe_inject_last_chance(self, turn_count: int) -> None:
        if self._last_chance_injected:
            return
        if turn_count < max(self.iteration_limit - _LAST_CHANCE_GAP, 1):
            return
        self._last_chance_injected = True
        self.messages.append(
            {
                "role": "user",
                "content": (
                    "You are running out of iterations. Inspect the current draft, "
                    "repair any failing step, and call get_pipeline as soon as the "
                    "ordered path looks coherent."
                ),
            }
        )


class _ToolBatchOutcome:
    def __init__(self) -> None:
        self.failures: List[Dict[str, Any]] = []
        self.exported: bool = False
