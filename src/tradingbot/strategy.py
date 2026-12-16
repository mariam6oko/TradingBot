"""Stratégie de suivi de tendance (swing, bougies 4 h, achat uniquement).

Règles :
- Filtre de tendance : clôture au-dessus de l'EMA 200 (on n'achète qu'en tendance haussière).
- Entrée : l'EMA rapide (20) est passée au-dessus de l'EMA lente (50) il y a au plus
  `cross_lookback` bougies, et le RSI est entre 50 et 70 (élan haussier sans surachat).
- Sortie « tendance » : l'EMA rapide repasse sous l'EMA lente.
Le stop loss et le take profit sont gérés par risk.py.
"""

from __future__ import annotations

from enum import StrEnum

import pandas as pd

from tradingbot.config import StrategyParams


class Signal(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


def generate_signals(df: pd.DataFrame, params: StrategyParams | None = None) -> pd.DataFrame:
    """Ajoute les colonnes booléennes `entry` et `exit_signal` (DataFrame avec indicateurs)."""
    p = params or StrategyParams()
    out = df.copy()
    above = out["ema_fast"] > out["ema_slow"]
    cross_up = above & ~above.shift(1, fill_value=False)
    cross_down = ~above & above.shift(1, fill_value=False)
    recent_cross_up = (
        cross_up.astype(int).rolling(p.cross_lookback, min_periods=1).max().astype(bool)
    )
    trend_ok = out["close"] > out["ema_trend"]
    rsi_ok = out["rsi"].between(p.rsi_min, p.rsi_max)
    ready = out[["ema_trend", "rsi", "atr"]].notna().all(axis=1)

    out["entry"] = ready & trend_ok & above & recent_cross_up & rsi_ok
    out["exit_signal"] = ready & cross_down
    return out


def decide(df_signals: pd.DataFrame, has_position: bool) -> Signal:
    """Décision sur la dernière bougie clôturée."""
    last = df_signals.iloc[-1]
    if has_position:
        return Signal.SELL if bool(last["exit_signal"]) else Signal.HOLD
    return Signal.BUY if bool(last["entry"]) else Signal.HOLD
