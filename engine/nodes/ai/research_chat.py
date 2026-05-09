import os
from typing import Any, Dict

from ..base import BaseStep

_DEFAULT_FALLBACK_MODEL = "gpt-4o-mini"


class ResearchChatStep(BaseStep):
    async def execute(self, config: Dict[str, Any], context: Any) -> Dict[str, Any]:
        prompt = str(config.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("ResearchChatStep requires a non-empty config['prompt']")

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set; ResearchChatStep cannot call the chat API"
            )

        try:
            from openai import APIError, AsyncOpenAI
        except ImportError as exc:
            raise RuntimeError(
                "openai package is not installed; cannot run ResearchChatStep"
            ) from exc

        model = self._resolve_model(config)
        client = AsyncOpenAI(
            api_key=api_key,
            base_url=os.getenv("OPENAI_BASE_URL") or None,
        )

        try:
            completion = await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
            )
        except APIError as exc:
            raise RuntimeError(
                "Chat completion failed (model={0}): {1}".format(model, exc)
            ) from exc

        choices = getattr(completion, "choices", None) or []
        if not choices:
            raise RuntimeError("Chat completion returned no choices (model={0})".format(model))
        content = (choices[0].message.content or "").strip()
        return {"content": content, "model": model}

    def _resolve_model(self, config: Dict[str, Any]) -> str:
        configured = config.get("model")
        if isinstance(configured, str) and configured.strip():
            return configured.strip()
        env_model = os.getenv("REACT_MODEL", "").strip()
        if env_model:
            return env_model
        return _DEFAULT_FALLBACK_MODEL
