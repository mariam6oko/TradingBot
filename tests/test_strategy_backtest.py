import numpy as np
import pandas as pd

from tradingbot.backtest import max_drawdown, run_backtest
from tradingbot.config import MarketParams, RiskParams
from tradingbot.indicators import add_indicators
from tradingbot.strategy import Signal, decide, generate_signals


def _trend_then_crash(seed: int = 0):
    """Hausse, repli (croisement baissier des EMA), puis reprise : génère des entrées."""
    rng = np.random.default_rng(seed)
    base = np.linspace(100, 160, 300)
    dip = np.linspace(160, 148, 40)
    rally = np.linspace(148, 190, 120)
    closes = np.concatenate([base, dip, rally])
    return closes + rng.normal(0, 1.2, len(closes))


def test_signaux_entree_en_tendance(ohlcv_factory):
    df = generate_signals(add_indicators(ohlcv_factory(_trend_then_crash())))
    assert df["entry"].any()
    # jamais d'entrée sous l'EMA 200
    assert (df.loc[df["entry"], "close"] > df.loc[df["entry"], "ema_trend"]).all()


def test_pas_d_entree_en_baisse(ohlcv_factory):
    closes = np.linspace(200, 100, 400) + np.sin(np.linspace(0, 40, 400))
    df = generate_signals(add_indicators(ohlcv_factory(closes)))
    assert not df["entry"].any()


def test_decide():
    df = pd.DataFrame({"entry": [False, True], "exit_signal": [False, False]})
    assert decide(df, has_position=False) == Signal.BUY
    assert decide(df, has_position=True) == Signal.HOLD
    df.loc[1, "exit_signal"] = True
    assert decide(df, has_position=True) == Signal.SELL


def test_backtest_coherent(ohlcv_factory):
    data = {"AAA/EUR": ohlcv_factory(_trend_then_crash())}
    res = run_backtest(data, 100.0, market=MarketParams(fee_rate=0.001, slippage=0))
    assert res.metrics["nb_trades"] >= 1
    # capital final = capital de départ + somme des gains nets
    assert abs(res.equity.iloc[-1] - (100 + sum(t.pnl for t in res.trades))) < 1e-6
    # aucune perte ne dépasse ~1 % du capital (+ marge pour gaps et frais)
    assert min(t.pnl for t in res.trades) > -1.5


def test_backtest_coupe_circuit(ohlcv_factory):
    # risque énorme par trade + effondrement : le coupe-circuit doit stopper le bot
    closes = np.concatenate([_trend_then_crash(), np.linspace(190, 60, 30)])
    df = ohlcv_factory(closes)
    risk = RiskParams(risk_per_trade=0.5, atr_stop_mult=15, max_drawdown=0.15, reward_risk=50)
    res = run_backtest({"AAA/EUR": df}, 100.0, risk=risk)
    assert res.halted_at is not None
    # plus aucune entrée après le déclenchement
    assert all(t.entry_time <= res.halted_at for t in res.trades)


def test_max_drawdown():
    eq = pd.Series([100, 120, 90, 130])
    assert max_drawdown(eq) == 0.25
