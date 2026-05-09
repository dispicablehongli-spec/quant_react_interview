from typing import Any, Dict, List, Optional


def get_catalog() -> List[Dict[str, Any]]:
    return [descriptor.summary() for descriptor in _DESCRIPTORS]


def get_details(kind: str) -> Dict[str, Any]:
    descriptor = _by_kind().get(kind)
    if descriptor is None:
        return {"error": "Unknown kind: {0}".format(kind)}
    return descriptor.details()


class _StepDescriptor:
    def __init__(
        self,
        kind: str,
        purpose: str,
        required_fields: List[str],
        sample: Dict[str, Any],
        notes: List[str],
        config_schema: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> None:
        self.kind = kind
        self.purpose = purpose
        self.required_fields = required_fields
        self.sample = sample
        self.notes = notes
        self.config_schema = config_schema or {}

    def summary(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "purpose": self.purpose,
            "required_fields": list(self.required_fields),
            "config_schema": self._copy_schema(),
            "example_config": dict(self.sample),
        }

    def details(self) -> Dict[str, Any]:
        payload = self.summary()
        payload["notes"] = list(self.notes)
        return payload

    def _copy_schema(self) -> Dict[str, Dict[str, Any]]:
        return {field: dict(spec) for field, spec in self.config_schema.items()}


def _by_kind() -> Dict[str, _StepDescriptor]:
    return {descriptor.kind: descriptor for descriptor in _DESCRIPTORS}


_DESCRIPTORS = [
    _StepDescriptor(
        kind="trigger.manual",
        purpose="Seed the draft with initial input values that downstream steps consume.",
        required_fields=[],
        sample={"universe": ["AAPL", "MSFT", "NVDA"]},
        config_schema={
            "universe": {
                "type": "array<string>",
                "required": False,
                "note": "Common convention: a list of symbols downstream steps reference.",
            },
        },
        notes=[
            "Always the first step in a draft.",
            "Output is the raw config dict; reference fields with $trigger_id['field_name'].",
            "Default step_id is 'trigger_manual' unless you pass step_id explicitly.",
        ],
    ),
    _StepDescriptor(
        kind="data.market_bars",
        purpose="Fetch grouped daily bar series for one or more symbols.",
        required_fields=["symbols"],
        sample={"symbols": "$trigger_manual['universe']", "lookback_days": 5},
        config_schema={
            "symbols": {
                "type": "array<string> or $-reference",
                "required": True,
                "note": (
                    "Either an inline list like ['AAPL','MSFT'] or a reference to an upstream "
                    "field, e.g. $trigger_manual['universe']."
                ),
            },
            "lookback_days": {
                "type": "integer",
                "required": False,
                "default": 5,
                "note": "Positive integer; how many trailing daily bars to keep per symbol.",
            },
        },
        notes=[
            "Output shape is a symbol -> list[{date, close}] mapping.",
            "Downstream momentum and rank steps consume this exact shape.",
            "A-share symbols (sh.* / sz.*) hit BaoStock; other symbols read the bundled dataset.",
        ],
    ),
    _StepDescriptor(
        kind="factor.momentum",
        purpose="Compute a momentum score map from grouped bars.",
        required_fields=["bars"],
        sample={"bars": "$data_market_bars", "window": 3},
        config_schema={
            "bars": {
                "type": "object_ref",
                "required": True,
                "note": (
                    "Must reference the FULL upstream output of data.market_bars, e.g. "
                    "$data_market_bars (no field accessor). Do NOT pass $data_market_bars['scores']."
                ),
            },
            "window": {
                "type": "integer",
                "required": False,
                "default": 3,
                "note": "Number of trailing closes used to compute momentum (>=2).",
            },
        },
        notes=[
            "Output is {scores: {symbol: float}, coverage: float, window: int}.",
            "The next rank step expects $factor_momentum['scores'] (the scores dict only).",
        ],
    ),
    _StepDescriptor(
        kind="factor.rank",
        purpose="Order symbols using a score mapping.",
        required_fields=["values"],
        sample={"values": "$factor_momentum['scores']", "descending": True},
        config_schema={
            "values": {
                "type": "object<string,float> ref",
                "required": True,
                "note": (
                    "A symbol->score dict. Typically $factor_momentum['scores']. "
                    "Passing the whole momentum output (without ['scores']) will fail."
                ),
            },
            "descending": {
                "type": "boolean",
                "required": False,
                "default": True,
                "note": "True means highest score first.",
            },
        },
        notes=[
            "Output is {ordered: [{symbol, score, rank}], top: [symbol, ...]}.",
            "Reference these downstream as $factor_rank['ordered'] or $factor_rank['top'].",
        ],
    ),
    _StepDescriptor(
        kind="research_chat",
        purpose="Generate a natural-language note about an upstream research output.",
        required_fields=["prompt"],
        sample={"prompt": "Explain this momentum ranking: $factor_rank['ordered']"},
        config_schema={
            "prompt": {
                "type": "string",
                "required": True,
                "note": (
                    "Plain text. May embed $-references inline; they are resolved at execution "
                    "time and substituted into the prompt as JSON-ish text."
                ),
            },
            "model": {
                "type": "string",
                "required": False,
                "note": "Optional override; defaults to env REACT_MODEL or gpt-4o-mini.",
            },
        },
        notes=[
            "Output is {content: string, model: string}.",
            "Be explicit in the prompt about which upstream value should be described.",
            "Requires OPENAI_API_KEY to be set at runtime.",
        ],
    ),
]
