"""Balayage de paramètres : réglage sur 2021-2024, vérification hors échantillon 2025+.

Usage : python notebooks/sweep_parametres.py
Attention au sur-ajustement : plus on teste de variantes, plus on trouve des « gagnants »
par hasard. Seule la colonne hors échantillon (OOS) compte pour juger.
"""

import itertools

import pandas as pd

from tradingbot.backtest import run_backtest
from tradingbot.config import MarketParams, RiskParams, StrategyParams, get_settings
from tradingbot.data import fetch_history

SYMBOLS = ("BTC/EUR", "ETH/EUR")
PERIODS = {"IS": ("2021-01-01", "2024-12-31"), "OOS": ("2025-01-01", None)}


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return df.resample(rule).agg(agg).dropna()


def main() -> None:
    exchange_id = get_settings().history_exchange_id
    raw = {s: fetch_history(exchange_id, s, "4h", "2020-01-01", None) for s in SYMBOLS}
    rows = []
    for tf in ["4h", "1D"]:
        data = {s: raw[s] if tf == "4h" else resample(raw[s], "1D") for s in SYMBOLS}
        warmup = pd.Timedelta(days=250 if tf == "1D" else 60)
        for stop, rr, rsi_max, lookback in itertools.product([2, 3], [2, 3], [70, 80], [3, 10]):
            sp = StrategyParams(rsi_max=rsi_max, cross_lookback=lookback)
            rp = RiskParams(atr_stop_mult=stop, reward_risk=rr, max_drawdown=1.0)
            row = {"tf": tf, "stop": stop, "rr": rr, "rsi_max": rsi_max, "lookback": lookback}
            for name, (since, until) in PERIODS.items():
                start = pd.Timestamp(since, tz="UTC")
                end = pd.Timestamp(until, tz="UTC") if until else None
                sliced = {s: d.loc[start - warmup : end] for s, d in data.items()}
                m = run_backtest(sliced, 100, sp, rp, MarketParams(), start=start).metrics
                row |= {
                    f"{name}_ret": m["rendement_total_pct"],
                    f"{name}_dd": m["drawdown_max_pct"],
                    f"{name}_n": m["nb_trades"],
                    f"{name}_pf": m["profit_factor"],
                }
            rows.append(row)
    df = pd.DataFrame(rows).sort_values("IS_ret", ascending=False)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
