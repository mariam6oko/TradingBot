"""Indicateurs techniques calculés en pandas (aucune dépendance TA-Lib).

Formules standard :
- EMA : moyenne mobile exponentielle, alpha = 2 / (période + 1).
- RSI : méthode de Wilder (lissage alpha = 1 / période).
- ATR : moyenne (Wilder) du « vrai range » = max(H-L, |H-Cprec|, |L-Cprec|).
- MACD : EMA12 - EMA26, signal = EMA9 du MACD.
"""

from __future__ import annotations

import pandas as pd

from tradingbot.config import StrategyParams


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(period, min_periods=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss
    out = 100 - 100 / (1 + rs)
    # Aucune perte sur la période : RSI = 100 ; aucun mouvement : RSI neutre = 50
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(~((avg_loss == 0) & (avg_gain == 0)), 50.0)
    return out.where(avg_gain.notna())


def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift(1)
    ranges = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    return true_range(df).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"macd": line, "macd_signal": sig, "macd_hist": line - sig})


def add_indicators(df: pd.DataFrame, params: StrategyParams | None = None) -> pd.DataFrame:
    """Ajoute au DataFrame OHLCV toutes les colonnes utilisées par la stratégie."""
    p = params or StrategyParams()
    out = df.copy()
    out["ema_fast"] = ema(out["close"], p.ema_fast)
    out["ema_slow"] = ema(out["close"], p.ema_slow)
    out["ema_trend"] = ema(out["close"], p.ema_trend)
    out["rsi"] = rsi(out["close"], p.rsi_period)
    out["atr"] = atr(out, p.atr_period)
    out = out.join(macd(out["close"]))
    return out
