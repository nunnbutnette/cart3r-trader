from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

app = FastAPI(title="CART3R.TRADER", version="0.1.0")
app.mount("/static", StaticFiles(directory="static"), name="static")

WATCHLISTS = {
    "stocks": ["AAPL", "MSFT", "NVDA", "TSLA", "SPY"],
    "crypto": ["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD"],
    "forex": ["EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD"],
    "futures": ["MNQ", "NQ", "MES", "ES", "MGC", "GC", "SIL", "SI"],
}
FUTURES = {
    # Illustrative contract multipliers and simulated initial margins.
    # Margin values are placeholders, NOT current broker/exchange requirements.
    "MNQ": {"name": "Micro E-mini Nasdaq-100", "multiplier": 2.0, "margin": 2000.0, "unit": "$/index point"},
    "NQ":  {"name": "E-mini Nasdaq-100", "multiplier": 20.0, "margin": 20000.0, "unit": "$/index point"},
    "MES": {"name": "Micro E-mini S&P 500", "multiplier": 5.0, "margin": 1500.0, "unit": "$/index point"},
    "ES":  {"name": "E-mini S&P 500", "multiplier": 50.0, "margin": 15000.0, "unit": "$/index point"},
    "MGC": {"name": "Micro Gold", "multiplier": 10.0, "margin": 1500.0, "unit": "$/1.00 gold move"},
    "GC":  {"name": "Gold", "multiplier": 100.0, "margin": 15000.0, "unit": "$/1.00 gold move"},
    "SIL": {"name": "Micro Silver", "multiplier": 1000.0, "margin": 3000.0, "unit": "$/1.00 silver move"},
    "SI":  {"name": "Silver", "multiplier": 5000.0, "margin": 15000.0, "unit": "$/1.00 silver move"},
}
BASES = {
    "AAPL": 190.0, "MSFT": 420.0, "NVDA": 135.0, "TSLA": 250.0, "SPY": 550.0,
    "BTC-USD": 68000.0, "ETH-USD": 3500.0, "SOL-USD": 155.0, "XRP-USD": 0.55,
    "EUR/USD": 1.08, "GBP/USD": 1.27, "USD/JPY": 150.0, "AUD/USD": 0.66,
    "MNQ": 21000.0, "NQ": 21000.0, "MES": 6000.0, "ES": 6000.0,
    "MGC": 2700.0, "GC": 2700.0, "SIL": 32.0, "SI": 32.0,
}
PAPER = {"cash": 10000.0, "positions": {}, "trades": []}


class PaperOrder(BaseModel):
    symbol: str
    side: str
    quantity: float = Field(gt=0, le=1_000_000)


def ema(values: list[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    alpha = 2 / (period + 1)
    prev = seed
    for i in range(period, len(values)):
        prev = values[i] * alpha + prev * (1 - alpha)
        out[i] = prev
    return out


def rsi(values: list[float], period: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return out
    gains, losses = [], []
    for i in range(1, period + 1):
        change = values[i] - values[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
    avg_gain, avg_loss = sum(gains) / period, sum(losses) / period
    out[period] = 100 if avg_loss == 0 else 100 - 100 / (1 + avg_gain / avg_loss)
    for i in range(period + 1, len(values)):
        change = values[i] - values[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0)) / period
        out[i] = 100 if avg_loss == 0 else 100 - 100 / (1 + avg_gain / avg_loss)
    return out


def calculate_indicators(candles: list[dict[str, Any]]) -> dict[str, list]:
    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    e9, e21 = ema(closes, 9), ema(closes, 21)
    fast, slow = ema(closes, 12), ema(closes, 26)
    macd_line = [None if fast[i] is None or slow[i] is None else fast[i] - slow[i] for i in range(len(closes))]
    macd_values = [v for v in macd_line if v is not None]
    signal_compact = ema(macd_values, 9)
    macd_signal: list[float | None] = [None] * len(closes)
    j = 0
    for i, value in enumerate(macd_line):
        if value is not None:
            macd_signal[i] = signal_compact[j]
            j += 1
    histogram = [None if macd_line[i] is None or macd_signal[i] is None else macd_line[i] - macd_signal[i] for i in range(len(closes))]
    true_ranges = []
    for i in range(len(candles)):
        prev_close = closes[i - 1] if i else closes[i]
        true_ranges.append(max(highs[i] - lows[i], abs(highs[i] - prev_close), abs(lows[i] - prev_close)))
    atr = ema(true_ranges, 14)
    return {"ema9": e9, "ema21": e21, "rsi14": rsi(closes), "macd": macd_line,
            "macd_signal": macd_signal, "macd_hist": histogram, "atr14": atr}


def get_candles(symbol: str, interval: str = "5m", count: int = 240) -> list[dict]:
    if symbol not in BASES:
        raise HTTPException(404, "Unknown symbol")
    seed = sum(ord(ch) for ch in symbol) + sum(ord(ch) for ch in interval)
    rng = random.Random(seed)
    base = BASES[symbol]
    volatility = 0.0025 if base > 10 else 0.0015
    if "USD" in symbol and "/" not in symbol and base > 1000:
        volatility = 0.003
    if "/" in symbol:
        volatility = 0.0008
    now = datetime.now(timezone.utc)
    minutes = {"1m": 1, "5m": 5, "15m": 15, "1h": 60}[interval]
    price = base * 0.97
    candles = []
    for i in range(count):
        drift = 0.00008 * math.sin(i / 17) + 0.00004 * math.cos(i / 31)
        change = rng.gauss(drift, volatility)
        open_price = price
        close = max(base * 0.5, open_price * (1 + change))
        wick = abs(rng.gauss(volatility * 0.55, volatility * 0.2))
        high = max(open_price, close) * (1 + wick)
        low = min(open_price, close) * (1 - wick)
        stamp = now - timedelta(minutes=minutes * (count - i))
        candles.append({"time": stamp.isoformat(), "open": round(open_price, 6),
                        "high": round(high, 6), "low": round(low, 6),
                        "close": round(close, 6), "volume": round(rng.uniform(100, 10000), 2)})
        price = close
    return candles


def signal_for(candles: list[dict]) -> dict:
    ind = calculate_indicators(candles)
    i = len(candles) - 1
    last = candles[i]["close"]
    vals = {k: v[i] for k, v in ind.items()}
    reasons = []
    required = ["ema9", "ema21", "rsi14", "macd_hist", "atr14"]
    if any(vals[k] is None for k in required):
        return {"signal": "HOLD", "reasons": ["Not enough candles to calculate all indicators."], "indicators": vals}
    bullish = vals["ema9"] > vals["ema21"]
    bearish = vals["ema9"] < vals["ema21"]
    if bullish: reasons.append("EMA 9 is above EMA 21 (short-term trend filter bullish).")
    elif bearish: reasons.append("EMA 9 is below EMA 21 (short-term trend filter bearish).")
    else: reasons.append("EMA 9 and EMA 21 are equal; trend filter is neutral.")
    if 50 < vals["rsi14"] < 70: reasons.append("RSI is between 50 and 70 (positive momentum, not above the rule's ceiling).")
    elif 30 < vals["rsi14"] < 50: reasons.append("RSI is between 30 and 50 (negative momentum, not below the rule's floor).")
    elif vals["rsi14"] >= 70: reasons.append("RSI is 70 or higher; the BUY rule is blocked by its momentum ceiling.")
    else: reasons.append("RSI is 30 or lower; the SELL rule is blocked by its momentum floor.")
    if vals["macd_hist"] > 0: reasons.append("MACD histogram is positive.")
    else: reasons.append("MACD histogram is zero or negative.")
    if bullish and 50 < vals["rsi14"] < 70 and vals["macd_hist"] > 0:
        action = "BUY"
    elif bearish and 30 < vals["rsi14"] < 50 and vals["macd_hist"] < 0:
        action = "SELL"
    else:
        action = "HOLD"
        reasons.append("The complete rule set is not aligned; no entry signal.")
    stop_distance = 1.5 * vals["atr14"]
    return {"signal": action, "price": last, "stop_distance": stop_distance,
            "illustrative_stop": last - stop_distance if action == "BUY" else last + stop_distance,
            "illustrative_target": last + 2 * stop_distance if action == "BUY" else last - 2 * stop_distance,
            "reasons": reasons, "indicators": vals,
            "rule": "BUY: EMA9>EMA21, RSI 50–70, MACD histogram>0. SELL: EMA9<EMA21, RSI 30–50, MACD histogram<0. Otherwise HOLD."}


@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/api/config")
def config():
    return {"watchlists": WATCHLISTS, "intervals": ["1m", "5m", "15m", "1h"],
            "futures": FUTURES, "data_mode": "SIMULATED"}


@app.get("/api/market")
def market(asset_class: str = "stocks", symbol: str = "AAPL", interval: str = "5m"):
    if asset_class not in WATCHLISTS or symbol not in WATCHLISTS[asset_class]:
        raise HTTPException(400, "Symbol does not belong to selected asset class")
    if interval not in ["1m", "5m", "15m", "1h"]:
        raise HTTPException(400, "Unsupported interval")
    candles = get_candles(symbol, interval)
    ind = calculate_indicators(candles)
    latest = {k: v[-1] for k, v in ind.items()}
    sig = signal_for(candles)
    return {"symbol": symbol, "asset_class": asset_class, "interval": interval,
            "candles": candles, "indicators": latest, "signal": sig,
            "data_mode": "SIMULATED", "updated_at": datetime.now(timezone.utc).isoformat()}


@app.get("/api/backtest")
def backtest(asset_class: str = "stocks", symbol: str = "AAPL", interval: str = "5m",
             initial_cash: float = 10000, fee_bps: float = 5, slippage_bps: float = 2):
    if asset_class not in WATCHLISTS or symbol not in WATCHLISTS[asset_class]:
        raise HTTPException(400, "Symbol does not belong to selected asset class")
    candles = get_candles(symbol, interval, 500)
    ind = calculate_indicators(candles)
    if asset_class == "futures":
        spec = FUTURES[symbol]
        cash, qty, entry = initial_cash, 0.0, 0.0
        trades = []
        for i in range(30, len(candles)):
            close = candles[i]["close"]
            e9, e21, rv, mh = ind["ema9"][i], ind["ema21"][i], ind["rsi14"][i], ind["macd_hist"][i]
            action = "HOLD"
            if None not in (e9, e21, rv, mh):
                if e9 > e21 and 50 < rv < 70 and mh > 0: action = "BUY"
                elif e9 < e21 and 30 < rv < 50 and mh < 0: action = "SELL"
            if action == "BUY" and qty == 0:
                entry = close
                qty = 1
                trades.append({"side": "BUY", "price": close, "time": candles[i]["time"]})
            elif action == "SELL" and qty > 0:
                pnl = (close - entry) * spec["multiplier"] * qty
                cash += pnl
                trades.append({"side": "SELL", "price": close, "time": candles[i]["time"], "pnl": round(pnl, 2)})
                qty, entry = 0.0, 0.0
        unrealized = (candles[-1]["close"] - entry) * spec["multiplier"] * qty if qty else 0.0
        final_value = cash + unrealized
        return {"symbol": symbol, "initial_cash": initial_cash, "final_equity": round(final_value, 2),
                "return_pct": round((final_value / initial_cash - 1) * 100, 2),
                "closed_trades": sum(1 for t in trades if t["side"] == "SELL"),
                "trade_events": trades, "fee_bps": fee_bps, "slippage_bps": slippage_bps,
                "data_mode": "SIMULATED",
                "note": f"Illustrative one-contract {symbol} backtest on generated data; simplified P/L, no intraday margin or realistic fills."}
    cash, qty, entry = initial_cash, 0.0, 0.0
    trades, equity = [], []
    for i in range(30, len(candles)):
        close = candles[i]["close"]
        e9, e21, rv, mh = ind["ema9"][i], ind["ema21"][i], ind["rsi14"][i], ind["macd_hist"][i]
        action = "HOLD"
        if None not in (e9, e21, rv, mh):
            if e9 > e21 and 50 < rv < 70 and mh > 0: action = "BUY"
            elif e9 < e21 and 30 < rv < 50 and mh < 0: action = "SELL"
        cost = fee_bps / 10000
        slip = slippage_bps / 10000
        if action == "BUY" and qty == 0:
            spend = cash * 0.95
            fill = close * (1 + slip)
            qty = spend / (fill * (1 + cost))
            cash -= qty * fill * (1 + cost)
            entry = fill
            trades.append({"side": "BUY", "price": fill, "time": candles[i]["time"]})
        elif action == "SELL" and qty > 0:
            fill = close * (1 - slip)
            cash += qty * fill * (1 - cost)
            trades.append({"side": "SELL", "price": fill, "time": candles[i]["time"]})
            qty, entry = 0.0, 0.0
        equity.append(cash + qty * close)
    final_value = cash + qty * candles[-1]["close"]
    return {"symbol": symbol, "initial_cash": initial_cash, "final_equity": round(final_value, 2),
            "return_pct": round((final_value / initial_cash - 1) * 100, 2),
            "closed_trades": sum(1 for t in trades if t["side"] == "SELL"),
            "trade_events": trades, "fee_bps": fee_bps, "slippage_bps": slippage_bps,
            "data_mode": "SIMULATED", "note": "Illustrative backtest on generated data; not evidence of future performance."}


@app.post("/api/paper/order")
def paper_order(order: PaperOrder):
    symbol = order.symbol.strip().upper()
    side = order.side.strip().upper()
    if symbol not in BASES:
        raise HTTPException(400, "Choose a supported symbol.")
    if side not in ("BUY", "SELL"):
        raise HTTPException(400, "Choose BUY or SELL.")
    qty = float(order.quantity)
    if not math.isfinite(qty) or qty <= 0:
        raise HTTPException(400, "Quantity must be a positive number.")

    price = get_candles(symbol, "5m", 240)[-1]["close"]
    if not math.isfinite(price) or price <= 0:
        raise HTTPException(500, "Could not calculate a valid reference price.")

    if symbol in FUTURES:
        if not qty.is_integer():
            raise HTTPException(400, "Futures quantity must be a whole number of contracts.")
        spec = FUTURES[symbol]
        signed_delta = qty if side == "BUY" else -qty
        pos = PAPER["positions"].get(symbol, {
            "quantity": 0.0, "average_price": 0.0, "margin_used": 0.0
        })
        old_qty = float(pos["quantity"])
        new_qty = old_qty + signed_delta
        realized = 0.0

        # If an order offsets an existing position, close that portion first.
        if old_qty != 0 and old_qty * signed_delta < 0:
            close_qty = min(abs(old_qty), abs(signed_delta))
            realized = (1 if old_qty > 0 else -1) * (price - pos["average_price"]) * spec["multiplier"] * close_qty
            released_margin = pos["margin_used"] * (close_qty / abs(old_qty))
            PAPER["cash"] += released_margin + realized
            pos["margin_used"] -= released_margin
            remaining_old = old_qty + (close_qty if old_qty < 0 else -close_qty)
            remaining_delta = signed_delta + (close_qty if signed_delta < 0 else -close_qty)
            if abs(remaining_old) < 1e-10:
                remaining_old = 0.0
            if abs(remaining_delta) < 1e-10:
                remaining_delta = 0.0
            old_qty = remaining_old
            signed_delta = remaining_delta
            pos["quantity"] = old_qty

        # Any remaining delta opens/adds to a position.
        if abs(signed_delta) > 1e-10:
            if old_qty != 0 and old_qty * signed_delta > 0:
                combined = abs(old_qty) + abs(signed_delta)
                pos["average_price"] = (
                    abs(old_qty) * pos["average_price"] + abs(signed_delta) * price
                ) / combined
            else:
                pos["average_price"] = price
            required_margin = abs(signed_delta) * spec["margin"]
            if required_margin > PAPER["cash"] + 1e-8:
                raise HTTPException(
                    400,
                    f"Insufficient paper cash for {symbol}: estimated simulated margin "
                    f"is ${required_margin:,.2f}; available cash is ${PAPER['cash']:,.2f}. "
                    f"Try a micro contract or reduce contract quantity."
                )
            PAPER["cash"] -= required_margin
            pos["margin_used"] = pos.get("margin_used", 0.0) + required_margin
            pos["quantity"] = old_qty + signed_delta

        if abs(pos["quantity"]) < 1e-10:
            PAPER["positions"].pop(symbol, None)
        else:
            PAPER["positions"][symbol] = pos
        trade = {
            "symbol": symbol, "side": side, "quantity": qty, "price": price,
            "time": datetime.now(timezone.utc).isoformat(),
            "realized_pnl": round(realized, 2), "asset_type": "FUTURES"
        }
    else:
        pos = PAPER["positions"].get(symbol, {"quantity": 0.0, "average_price": 0.0})
        if side == "BUY":
            cost = qty * price
            if cost > PAPER["cash"] + 1e-8:
                raise HTTPException(400, f"Insufficient paper cash: BUY costs ${cost:,.2f}; available ${PAPER['cash']:,.2f}.")
            new_qty = pos["quantity"] + qty
            pos["average_price"] = ((pos["quantity"] * pos["average_price"]) + cost) / new_qty
            pos["quantity"] = new_qty
            PAPER["positions"][symbol] = pos
            PAPER["cash"] -= cost
        else:
            if pos["quantity"] + 1e-10 < qty:
                raise HTTPException(400, f"Insufficient {symbol} position: you own {pos['quantity']:.8f} units and requested {qty:.8f}.")
            PAPER["cash"] += qty * price
            pos["quantity"] -= qty
            if pos["quantity"] <= 1e-10:
                PAPER["positions"].pop(symbol, None)
            else:
                PAPER["positions"][symbol] = pos
        trade = {"symbol": symbol, "side": side, "quantity": qty, "price": price,
                 "time": datetime.now(timezone.utc).isoformat(), "asset_type": "SPOT"}
    PAPER["trades"].insert(0, trade)
    return {"trade": trade, "portfolio": portfolio()}


def portfolio():
    market_values = {}
    futures_equity_adjustment = 0.0
    for symbol, pos in PAPER["positions"].items():
        px = get_candles(symbol, "5m", 240)[-1]["close"]
        if symbol in FUTURES:
            spec = FUTURES[symbol]
            unrealized = pos["quantity"] * (px - pos["average_price"]) * spec["multiplier"]
            market_values[symbol] = {
                "quantity": pos["quantity"], "average_price": pos["average_price"],
                "last_price": px, "market_value": pos["margin_used"],
                "margin_used": pos["margin_used"], "unrealized_pnl": unrealized,
                "contract_name": spec["name"], "multiplier": spec["multiplier"],
                "unit": spec["unit"], "asset_type": "FUTURES"
            }
            futures_equity_adjustment += pos["margin_used"] + unrealized
        else:
            market_values[symbol] = {"quantity": pos["quantity"], "average_price": pos["average_price"],
                                     "last_price": px, "market_value": pos["quantity"] * px,
                                     "unrealized_pnl": pos["quantity"] * (px - pos["average_price"]),
                                     "asset_type": "SPOT"}
    spot_value = sum(v["market_value"] for s, v in market_values.items() if s not in FUTURES)
    total = PAPER["cash"] + spot_value + futures_equity_adjustment
    return {"cash": round(PAPER["cash"], 2), "positions": market_values,
            "total_equity": round(total, 2), "trades": PAPER["trades"][:30],
            "mode": "PAPER ONLY — in-memory"}


@app.get("/api/paper/portfolio")
def get_portfolio():
    return portfolio()


@app.post("/api/paper/reset")
def reset_paper():
    PAPER["cash"], PAPER["positions"], PAPER["trades"] = 10000.0, {}, []
    return portfolio()


@app.get("/api/risk")
def risk(equity: float = 10000, risk_pct: float = 0.5, entry: float = 100,
         stop: float = 98, symbol: str = ""):
    if equity <= 0 or not 0 < risk_pct <= 2 or entry <= 0 or stop <= 0 or entry == stop:
        raise HTTPException(400, "Use positive equity/prices, risk 0–2%, and different entry/stop prices.")
    risk_budget = equity * risk_pct / 100
    if symbol in FUTURES:
        spec = FUTURES[symbol]
        risk_per_contract = abs(entry - stop) * spec["multiplier"]
        contracts = math.floor(risk_budget / risk_per_contract)
        return {"risk_budget": round(risk_budget, 2), "quantity": contracts,
                "notional": round(contracts * entry * spec["multiplier"], 2),
                "risk_per_contract": round(risk_per_contract, 2),
                "risk_pct": risk_pct, "symbol": symbol,
                "note": f"{symbol}: ${risk_per_contract:,.2f} risk per contract at this stop distance; whole-contract sizing only. Check actual broker margin and tick value."}
    qty = risk_budget / abs(entry - stop)
    return {"risk_budget": round(risk_budget, 2), "quantity": round(qty, 6),
            "notional": round(qty * entry, 2), "risk_pct": risk_pct,
            "note": "Sizing illustration only; ignores gaps, spread, liquidity, and execution uncertainty."}
