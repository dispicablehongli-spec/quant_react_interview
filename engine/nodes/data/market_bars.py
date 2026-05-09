import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..base import BaseStep

_LOCAL_DATASET_PATH = Path(__file__).resolve().parents[3] / "datasets" / "daily_bars.json"
_local_cache: Optional[Dict[str, List[Dict[str, Any]]]] = None


def _load_local_bars() -> Dict[str, List[Dict[str, Any]]]:
    global _local_cache
    if _local_cache is None:
        with open(_LOCAL_DATASET_PATH, "r", encoding="utf-8") as handle:
            _local_cache = json.load(handle)
    return _local_cache


def _is_baostock_symbol(symbol: str) -> bool:
    return symbol.startswith("sh.") or symbol.startswith("sz.")


class MarketBarsStep(BaseStep):
    async def execute(self, config: Dict[str, Any], context: Any) -> Dict[str, List[Dict[str, Any]]]:
        symbols = self._coerce_symbols(config.get("symbols"))
        lookback_days = int(config.get("lookback_days", 5))
        if lookback_days <= 0:
            raise ValueError("lookback_days must be a positive integer")

        grouped: Dict[str, List[Dict[str, Any]]] = {}
        baostock_symbols = [s for s in symbols if _is_baostock_symbol(s)]
        local_symbols = [s for s in symbols if not _is_baostock_symbol(s)]

        if baostock_symbols:
            grouped.update(self._fetch_baostock_bars(baostock_symbols, lookback_days))
        for symbol in local_symbols:
            grouped[symbol] = self._fetch_local_bars(symbol, lookback_days)

        return grouped

    def _coerce_symbols(self, raw: Any) -> List[str]:
        if raw is None:
            raise ValueError("MarketBarsStep requires config['symbols']")
        if isinstance(raw, str):
            return [raw]
        if isinstance(raw, list):
            if not raw:
                raise ValueError("MarketBarsStep received an empty symbols list")
            return [str(item) for item in raw]
        raise ValueError("MarketBarsStep config['symbols'] must be a string or list")

    def _fetch_local_bars(self, symbol: str, lookback_days: int) -> List[Dict[str, Any]]:
        dataset = _load_local_bars()
        series = dataset.get(symbol)
        if series is None:
            raise KeyError("No local bars available for symbol: {0}".format(symbol))
        truncated = series[-lookback_days:]
        return [{"date": item["date"], "close": float(item["close"])} for item in truncated]

    def _fetch_baostock_bars(
        self,
        symbols: List[str],
        lookback_days: int,
    ) -> Dict[str, List[Dict[str, Any]]]:
        # BaoStock SDK is synchronous; for this scope we keep it inline. In a
        # production setting wrap each query in `asyncio.to_thread` to avoid
        # blocking the event loop.
        try:
            import baostock as bs
        except ImportError as exc:
            raise RuntimeError(
                "baostock is not installed; cannot query symbols: {0}".format(symbols)
            ) from exc

        end = date.today()
        start = end - timedelta(days=lookback_days * 2)
        end_str = end.isoformat()
        start_str = start.isoformat()

        login_result = bs.login()
        if login_result.error_code != "0":
            raise RuntimeError(
                "BaoStock login failed: code={0} msg={1}".format(
                    login_result.error_code, login_result.error_msg
                )
            )
        try:
            grouped: Dict[str, List[Dict[str, Any]]] = {}
            for symbol in symbols:
                grouped[symbol] = self._query_one_baostock_symbol(
                    bs, symbol, start_str, end_str, lookback_days
                )
            return grouped
        finally:
            bs.logout()

    def _query_one_baostock_symbol(
        self,
        bs: Any,
        symbol: str,
        start: str,
        end: str,
        lookback_days: int,
    ) -> List[Dict[str, Any]]:
        rs = bs.query_history_k_data_plus(
            symbol,
            "date,close",
            start_date=start,
            end_date=end,
            frequency="d",
            adjustflag="3",
        )
        if rs.error_code != "0":
            raise RuntimeError(
                "BaoStock query failed for {0}: {1}".format(symbol, rs.error_msg)
            )
        rows: List[Dict[str, Any]] = []
        while rs.next():
            row = rs.get_row_data()
            if not row or len(row) < 2 or row[1] in (None, "", "null"):
                continue
            rows.append({"date": row[0], "close": float(row[1])})
        if not rows:
            raise RuntimeError(
                "BaoStock returned no rows for {0} in window {1}..{2}".format(
                    symbol, start, end
                )
            )
        return rows[-lookback_days:]
