"""Daily price history for research backtests: Yahoo Finance chart API, cached as normalised CSV.

Research data only (never used to price live orders). Yahoo's terms restrict redistribution, so the raw
cache stays in data/raw/ (git-ignored); the evidence manifest records each file's SHA-256 so a re-fetch
can be checked against the original. Adjusted prices include dividends and splits.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

CACHE = Path(__file__).resolve().parents[3] / "data" / "raw" / "yahoo"
URL = "https://query2.finance.yahoo.com/v8/finance/chart/{sym}?{q}"
START_EPOCH = 725_846_400  # 1993-01-01
USER_AGENT = "Mozilla/5.0 (research; moneytree)"


@dataclass(frozen=True)
class Bar:
    day: date
    open: float  # adjusted to the same basis as adj_close
    close: float  # adjusted close (total return basis)
    high: float = math.nan  # adjusted like open; NaN in caches written before highs/lows were stored
    low: float = math.nan


def _parse(payload: dict[str, object]) -> list[Bar]:
    result = payload["chart"]["result"][0]  # type: ignore[index]
    ts = result["timestamp"]
    quote = result["indicators"]["quote"][0]
    adj = result["indicators"]["adjclose"][0]["adjclose"]
    bars: list[Bar] = []
    rows = zip(ts, quote["open"], quote["close"], quote["high"], quote["low"], adj, strict=True)
    for t, o, c, h, lo, a in rows:
        if None in (o, c, h, lo, a) or c <= 0:
            continue  # holidays/halts return nulls
        ratio = a / c
        bars.append(Bar(datetime.fromtimestamp(t, UTC).date(), o * ratio, a, h * ratio, lo * ratio))
    return bars


def fetch(symbol: str) -> list[Bar]:
    q = urllib.parse.urlencode(
        {
            "period1": START_EPOCH,
            "period2": int(time.time()),
            "interval": "1d",
            "events": "div,split",
            "includeAdjustedClose": "true",
        }
    )
    req = urllib.request.Request(  # noqa: S310 - fixed https host
        URL.format(sym=urllib.parse.quote(symbol), q=q), headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310  # nosec B310
        return _parse(json.loads(resp.read()))


def path_for(symbol: str) -> Path:
    return CACHE / f"{symbol.replace('^', '_').upper()}.csv"


def save(symbol: str, bars: list[Bar]) -> Path:
    p = path_for(symbol)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "close", "high", "low"])
        for b in bars:
            w.writerow([b.day.isoformat(), *(f"{x:.6f}" for x in (b.open, b.close, b.high, b.low))])
    return p


def load(symbol: str) -> list[Bar]:
    with path_for(symbol).open() as f:
        return [
            Bar(
                date.fromisoformat(r["date"]),
                float(r["open"]),
                float(r["close"]),
                float(r.get("high") or "nan"),
                float(r.get("low") or "nan"),
            )
            for r in csv.DictReader(f)
        ]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ensure(symbols: list[str], *, refresh: bool = False, pause: float = 1.0) -> dict[str, str]:
    """Fetch any missing symbols (or all with refresh). Returns {symbol: sha256 of cached file}."""
    hashes: dict[str, str] = {}
    for sym in symbols:
        p = path_for(sym)
        if refresh or not p.exists():
            save(sym, fetch(sym))
            time.sleep(pause)
        hashes[sym] = sha256(p)
    return hashes
