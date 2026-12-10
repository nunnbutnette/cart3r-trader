# CART3R.TRADER — MVP (Build 003)

A personal browser-based trading research terminal. This first build is **paper-trading only** and uses deterministic simulated candles. It does not connect to a broker or place real orders.

## Features
- Stocks, crypto, and forex watchlists
- Simulated OHLC candles with an explicit SIMULATED DATA label
- Transparent EMA(9/21), RSI(14), MACD(12/26/9), and ATR(14) calculations
- Rule-based BUY / SELL / HOLD signals with human-readable reasons
- ATR-based stop/target illustration and position-size calculator
- Simple historical backtest with fees and slippage assumptions
- Paper buy/sell ledger (in-memory; resets when the server restarts)

## Run locally
Requires Python 3.10+.

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://127.0.0.1:8000

## Signal logic (educational baseline, not a recommendation)
- BUY: EMA9 > EMA21, RSI between 50 and 70, and MACD histogram > 0
- SELL: EMA9 < EMA21, RSI between 30 and 50, and MACD histogram < 0
- Otherwise HOLD
- The signal is a rules-based condition, not a probability or forecast.
- A backtest is not evidence of future performance. Results are sensitive to data quality, fees, slippage, and overfitting.

## Risk controls
- Paper trading only
- Default risk budget: 0.5% of paper equity per trade
- Position size = risk budget / (entry price - stop price)
- Stop distance illustration: 1.5 × ATR
- No leverage, broker connection, or automated live execution

## Live-data integration plan
Implement a provider adapter for each asset class and normalize provider output to:
`[{time, open, high, low, close, volume}]`.
Suggested providers to evaluate:
- Stocks: a licensed equities market-data API
- Crypto: an exchange market-data API or licensed aggregator
- Forex: a licensed FX data provider

Before connecting a provider, check its current API terms, exchange coverage, redistribution rules, rate limits, and real-time/delayed-data licensing. Store credentials in environment variables on the server; never put secret keys in browser JavaScript. Replace the simulated `get_candles()` function in `app.py` with provider adapters and preserve the `SIMULATED DATA` warning until real data is verified.

## Production hardening before real use
Add persistent storage, authentication, encrypted secrets, structured logs, tests, provider outage handling, timestamp/timezone normalization, corporate-action handling for equities, spread-aware FX pricing, exchange-specific crypto symbols, and independent strategy validation. Do not add live order execution without a separate, explicit design and safety review.


## Build 003 order-ticket fix
- Replaced the mobile Side dropdown with explicit BUY and SELL buttons.
- BUY is selected by default and the browser sends the selected side directly.
- Paper orders and portfolio marks now use the same deterministic reference-price calculation.
- Error messages distinguish insufficient cash on BUY from insufficient units on SELL.
- Fractional quantities remain supported.


## Build 003 — Futures markets
Added simulated futures watchlists and paper-order support:
- Nasdaq-100: MNQ Micro E-mini and NQ E-mini
- S&P 500: MES Micro E-mini and ES E-mini
- Gold: MGC Micro Gold and GC Gold
- Silver: SIL Micro Silver and SI Silver

Futures paper tickets use whole contracts, contract multipliers, simulated margin reservation, long/short positions, and marked-to-market unrealized P/L. The futures backtest is a simplified one-contract illustration on generated prices.

**Important:** All futures prices are generated demonstration data. Contract multipliers are provided for educational sizing calculations; simulated margin figures are placeholders and are not current exchange or broker requirements. No live market feed, rollover calendar, commissions, exchange fees, broker margin, liquidation logic, or broker order routing is connected. Verify current contract specifications and margin with your broker before using any real account.
