import numpy as np
import pandas as pd
import pytest

from tradingbot import indicators as ind
from tradingbot.data import drop_unclosed_candle


def test_sma_simple():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    out = ind.sma(s, 3)
    assert np.isnan(out.iloc[1])
    assert out.iloc[2] == pytest.approx(2.0)
    assert out.iloc[4] == pytest.approx(4.0)


def test_ema_calcul_a_la_main():
    # alpha = 2/(3+1) = 0.5 ; EMA = 0.5*prix + 0.5*EMA précédente
    s = pd.Series([2, 4, 6, 8], dtype=float)
    out = ind.ema(s, 3)
    # sans ajustement : 2 -> 3 -> 4.5 -> 6.25 ; les 2 premières valeurs sont masquées
    assert np.isnan(out.iloc[1])
    assert out.iloc[2] == pytest.approx(4.5)
    assert out.iloc[3] == pytest.approx(6.25)


def test_ema_serie_constante():
    s = pd.Series([10.0] * 50)
    assert ind.ema(s, 20).iloc[-1] == pytest.approx(10.0)


def test_rsi_hausse_continue_vaut_100():
    s = pd.Series(np.arange(1, 40), dtype=float)
    assert ind.rsi(s, 14).iloc[-1] == pytest.approx(100.0)


def test_rsi_baisse_continue_vaut_0():
    s = pd.Series(np.arange(40, 1, -1), dtype=float)
    assert ind.rsi(s, 14).iloc[-1] == pytest.approx(0.0)


def test_rsi_alternance_symetrique_proche_de_50():
    s = pd.Series([10, 11] * 50, dtype=float)
    assert ind.rsi(s, 14).iloc[-1] == pytest.approx(50.0, abs=3)


def test_rsi_calcul_a_la_main():
    # période 2, alpha = 0.5. Variations : +1, -1, +2
    s = pd.Series([10, 11, 10, 12], dtype=float)
    out = ind.rsi(s, 2)
    # gains : 0(NaN), 1, 0, 2 -> moyennes ewm sur [1,0,2] : 1, 0.5, 1.25
    # pertes : 0, 1, 0 -> 0, 0.5, 0.25 ; RS final = 5 -> RSI = 100 - 100/6
    assert out.iloc[3] == pytest.approx(100 - 100 / 6)


def test_true_range_tient_compte_des_gaps():
    df = pd.DataFrame(
        {"high": [10, 15], "low": [9, 14], "close": [9.5, 14.5], "open": [9.5, 14]},
        dtype=float,
    )
    tr = ind.true_range(df)
    # gap haussier : |H - Cprec| = 15 - 9.5 = 5.5 > H - L = 1
    assert tr.iloc[1] == pytest.approx(5.5)


def test_atr_range_constant(ohlcv_factory):
    df = ohlcv_factory([100.0] * 60, spread=2.0)  # high-low = 4 à chaque bougie
    assert ind.atr(df, 14).iloc[-1] == pytest.approx(4.0)


def test_macd_serie_constante_nulle():
    s = pd.Series([50.0] * 100)
    m = ind.macd(s)
    assert m["macd"].iloc[-1] == pytest.approx(0.0)
    assert m["macd_hist"].iloc[-1] == pytest.approx(0.0)


def test_add_indicators_colonnes(ohlcv_factory):
    df = ohlcv_factory(np.linspace(100, 200, 300))
    out = ind.add_indicators(df)
    for col in ["ema_fast", "ema_slow", "ema_trend", "rsi", "atr", "macd"]:
        assert col in out.columns
        assert not np.isnan(out[col].iloc[-1])


def test_drop_unclosed_candle(ohlcv_factory):
    df = ohlcv_factory([1, 2, 3], start="2024-01-01 00:00")
    # dernière bougie ouverte à 08:00, se termine à 12:00
    now = pd.Timestamp("2024-01-01 10:00", tz="UTC")
    assert len(drop_unclosed_candle(df, "4h", now)) == 2
    now = pd.Timestamp("2024-01-01 12:00", tz="UTC")
    assert len(drop_unclosed_candle(df, "4h", now)) == 3
