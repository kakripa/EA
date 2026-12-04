# Technical Analysis, Price Action & Strategy Engine (Phase 3)

## Technical Indicators (`app/indicators/`)
Each indicator is implemented independently with chronological input validation, finite positive price checks, and graceful handling of insufficient candle history (`IndicatorResult.is_valid = False`):
- `ema.py`: EMA 9, EMA 21, EMA 50 (`calculate_ema`, `calculate_ema_bundle`).
- `rsi.py`: Wilder-smoothed RSI 14 (`calculate_rsi`).
- `macd.py`: MACD 12, 26, 9 (`calculate_macd`).
- `bollinger.py`: Bollinger Bands 20, 2 (`calculate_bollinger_bands`).
- `atr.py`: Wilder-smoothed ATR 14 (`calculate_atr`).
- `adx.py`: Wilder ADX 14 with +DI / -DI (`calculate_adx`).
- `stochastic.py`: Slow Stochastic 14, 3, 3 (`calculate_stochastic`).

## Price Action Engine (`app/strategies/price_action.py`)
`PriceActionAnalyzer` detects:
- Bullish/bearish engulfing candles
- Pin bars and wick rejection candles
- Clustered support and resistance zones
- Swing structure (`HH`, `HL`, `LH`, `LL`)
- S/R breakouts, failed breakouts, and momentum shifts

Single-candle patterns never produce high-confidence directional signals in isolation; multi-factor structural confluence is required.

## Independent Strategies & Aggregation (`app/strategies/`)
`StrategyManager` evaluates all independent strategies without direct trade execution:
1. `EMATrendStrategy` (`trend.py`)
2. `RSIReversalStrategy` (`reversal.py`)
3. `MACDMomentumStrategy` (`trend.py`)
4. `BollingerBandStrategy` (`reversal.py`)
5. `PriceActionStrategy` (`price_action.py`)
6. `SupportResistanceStrategy` (`price_action.py`)
7. `VolatilityFilterStrategy` (`strategy_manager.py`)
8. `MultiTimeframeConfirmationStrategy` (`strategy_manager.py`)
9. `BreakoutStrategy` (`breakout.py`)

`SignalAggregator` (`signal_aggregator.py`) enforces the volatility filter veto, consensus agreement thresholds, and clamps expiry recommendations between 60 and 300 seconds.
