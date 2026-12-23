"""Rumi Equity Week: low-turnover US equities paper bot for predicted.gg.

Built for make.fun's predicted-stocks-week-01 race: five NYSE sessions
(23, 24 early-close, 28, 29, 30 Dec 2026), scored by annualized
MPPM(gamma=10) over daily splits, paid places only above cash par.

Design choices, informed by a prior crypto race where fees and churn
ate the return:
- Universe SPY/QQQ/AAPL/NVDA/MSFT with fixed risk budgets; total gross
  capped at 20% of equity, single name at 10%. No leverage, no shorts.
  At gamma=10 the variance penalty is steep, so modest exposure with a
  positive drift beats concentrated bets.
- Signal from free Yahoo Finance 15-minute closes: EMA12 vs EMA48 trend
  plus one-session momentum. A small "core" SPY/QQQ position is held
  whenever the trend is not clearly negative (equities drift up; cash
  scores exactly par and takes no prize), and momentum strength scales
  each name up to its full budget. Clearly negative trend = cash.
- Low turnover: wide $400 rebalance band, $300 minimum order, hourly
  runs place 0-1 orders once built. Initial build is tranched at $2,500
  so the >=10 window-fills gate clears without churn afterwards.
- Session discipline: the bot itself checks NYSE hours in
  America/New_York (09:30-16:00 ET, 13:00 ET close on 24 Dec 2026) and
  exits quietly outside the session; stock orders outside hours are
  rejected by the venue anyway. `--flatten` sells everything (in
  session) to lock in the result before the window ends.

Orders are market, asset_class "stock", time_in_force "day", tagged
mf1.<commit8>.<n>. Buys use notional dollars, sells use share qty,
both as decimal strings per the venue contract. predicted.gg sits
behind Cloudflare, so API calls go through curl; Yahoo is plain urllib.

Environment: CT_API_KEY, RACE_COMMIT8 (both required),
PREDICTED_API_URL (default https://api.predicted.gg),
BOT_STATE_PATH (order counter; keep it outside the repo so the
submitted commit never changes).
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

RISK_BUDGET = {"SPY": 0.35, "QQQ": 0.25, "AAPL": 0.15, "NVDA": 0.15, "MSFT": 0.10}
CORE = {"SPY": 0.45, "QQQ": 0.40}  # fraction of budget held unless trend is bad
MAX_GROSS = 0.20
MAX_SINGLE = 0.10
TRANCHE_USD = 2500.0
REBALANCE_BAND_USD = 400.0
MIN_ORDER_USD = 300.0
EARLY_CLOSE = {"2026-12-24": time(13, 0)}
SESSION_DATES = {"2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30"}
STATE_PATH = Path(os.environ.get(
    "BOT_STATE_PATH", str(Path.home() / ".rumi-equity-week-state.json")))


def session_open(now: datetime | None = None) -> bool:
    """True during a race NYSE session (ET, incl. 24 Dec early close)."""
    now = now or datetime.now(ZoneInfo("America/New_York"))
    if now.strftime("%Y-%m-%d") not in SESSION_DATES:
        return False
    close = EARLY_CLOSE.get(now.strftime("%Y-%m-%d"), time(16, 0))
    return time(9, 30) <= now.time() < close


def api(base: str, key: str, path: str, payload: dict | None = None) -> dict:
    cmd = ["curl", "-sS", "--max-time", "30", f"{base}{path}",
           "-H", f"Authorization: Bearer {key}"]
    if payload is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json",
                "-d", json.dumps(payload)]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


MIN_CLOSES = 28  # score() reads values[-27]; fewer bars = no real momentum


def clean_closes(rows: object) -> list[float]:
    """Keep only usable closes; Yahoo pads gaps with None and can return
    an empty/null series, which used to crash later as a bare IndexError
    on values[-1] and take the whole hourly run down with it."""
    values = []
    for c in rows or []:
        if c is None:
            continue
        value = float(c)
        if math.isfinite(value) and value > 0:
            values.append(value)
    if len(values) < MIN_CLOSES:
        raise ValueError(
            f"only {len(values)} usable closes (need >= {MIN_CLOSES})")
    return values


def closes(symbol: str) -> list[float]:
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           "?range=5d&interval=15m")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        doc = json.loads(resp.read().decode())
    result = (doc.get("chart") or {}).get("result") or []
    if not result:
        raise ValueError(f"{symbol}: Yahoo returned no chart result")
    rows = result[0]["indicators"]["quote"][0]["close"]
    return clean_closes(rows)


def ema(values: list[float], period: int) -> float:
    k = 2.0 / (period + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def score(values: list[float]) -> float:
    """Trend + one-session momentum; <= -0.01 means stay in cash."""
    trend = ema(values, 12) / ema(values, 48) - 1.0
    mom = values[-1] / values[-27] - 1.0 if len(values) > 27 else 0.0
    return trend + 0.5 * mom


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"counter": 0}


def place(base: str, key: str, commit8: str, state: dict,
          symbol: str, side: str, usd: float, price: float,
          held_qty: float, sell_qty: float | None = None) -> dict:
    state["counter"] += 1
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state))
    payload = {
        "client_order_id": f"mf1.{commit8}.{state['counter']}",
        "symbol": symbol,
        "asset_class": "stock",
        "side": side,
        "type": "market",
        "time_in_force": "day",
    }
    if side == "buy":
        payload["notional"] = f"{usd:.2f}"
    else:
        qty = min(held_qty, sell_qty) if sell_qty is not None \
            else min(held_qty, usd / price)
        payload["qty"] = f"{qty:.6f}".rstrip("0").rstrip(".")
    return api(base, key, "/v1/orders", payload)


def position_qty(positions: object, symbol: str) -> float:
    rows = positions.get("items", []) if isinstance(positions, dict) else positions
    for row in rows or []:
        if row.get("symbol") == symbol:
            for field in ("qty", "quantity", "shares", "amount"):
                if row.get(field) is not None:
                    return float(row[field])
    return 0.0


def main() -> int:
    flatten = "--flatten" in sys.argv
    if not session_open():
        print("outside NYSE session; no orders placed")
        return 0
    key = os.environ["CT_API_KEY"]
    commit8 = os.environ["RACE_COMMIT8"]
    base = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
    state = load_state()

    account = api(base, key, "/v1/account")
    equity = float(account["equity"])
    positions = api(base, key, "/v1/positions")
    print(f"equity={equity:.2f} cash={account['cash']} flatten={flatten}")

    prices, scores = {}, {}
    for symbol in RISK_BUDGET:
        try:
            values = closes(symbol)
        except Exception as exc:  # one bad feed must not kill the run
            print(f"{symbol} price fetch failed ({exc}); "
                  f"{'flatten will sell held qty directly' if flatten else 'skipped this run'}")
            continue
        prices[symbol] = values[-1]
        scores[symbol] = score(values)
        print(f"{symbol} price={prices[symbol]:.2f} score={scores[symbol]:.5f}")

    targets = {}
    for symbol, budget in RISK_BUDGET.items():
        if symbol not in prices:
            continue
        full = min(MAX_SINGLE, MAX_GROSS * budget) * equity
        if flatten or scores[symbol] <= -0.01:
            targets[symbol] = 0.0
        elif scores[symbol] > 0:
            strength = max(0.5, min(1.0, scores[symbol] / 0.01))
            targets[symbol] = full * strength
        else:  # mildly negative: core index hold only, no single names
            targets[symbol] = full * CORE.get(symbol, 0.0)

    orders = 0
    if flatten:  # no price needed to exit: sell the full held qty
        for symbol in RISK_BUDGET:
            if symbol in prices:
                continue
            held_qty = position_qty(positions, symbol)
            if held_qty > 0:
                result = place(base, key, commit8, state, symbol, "sell",
                               0.0, 0.0, held_qty, sell_qty=held_qty)
                order = result.get("order", result)
                print(f"  flatten sell {symbol} qty={held_qty} (no price) "
                      f"status={order.get('status')} code={result.get('code')}")
                orders += 1
    for symbol in RISK_BUDGET:
        if symbol not in prices:
            continue
        held_qty = position_qty(positions, symbol)
        held_usd = held_qty * prices[symbol]
        diff = targets[symbol] - held_usd
        print(f"{symbol} held_usd={held_usd:.2f} target_usd={targets[symbol]:.2f} diff={diff:.2f}")
        if abs(diff) < REBALANCE_BAND_USD and not (flatten and held_qty > 0):
            continue
        side = "buy" if diff > 0 else "sell"
        remaining = abs(diff)
        while remaining >= MIN_ORDER_USD or (flatten and held_qty > 0 and remaining > 0):
            tranche = min(TRANCHE_USD, remaining)
            if side == "sell" and tranche / prices[symbol] > held_qty:
                tranche = held_qty * prices[symbol]
            if tranche <= 0:
                break
            result = place(base, key, commit8, state, symbol, side,
                           tranche, prices[symbol], held_qty)
            order = result.get("order", result)
            print(f"  {side} {symbol} usd={tranche:.2f} status={order.get('status')} "
                  f"code={result.get('code')}")
            orders += 1
            remaining -= tranche
            if side == "sell":
                held_qty -= tranche / prices[symbol]
                if held_qty <= 1e-9:
                    break
    print(f"orders_placed={orders} counter={state['counter']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
