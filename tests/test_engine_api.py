"""Tests du bot en mode paper avec une fausse plateforme (aucun appel réseau)."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from conftest import make_ohlcv
from fastapi.testclient import TestClient

from tradingbot.broker import PaperBroker
from tradingbot.config import MarketParams, Settings
from tradingbot.engine import build_broker, run_once
from tradingbot.journal import Journal
from tradingbot.risk import Position


class FakeExchange:
    """Renvoie des bougies synthétiques (dernière bougie = encore ouverte, donc ignorée)."""

    def __init__(self, frames: dict[str, pd.DataFrame]):
        self.frames = frames

    def fetch_ohlcv(self, symbol, timeframe, limit=300):
        df = self.frames[symbol].tail(limit)
        rows = [
            [int(t.timestamp() * 1000), r.open, r.high, r.low, r.close, r.volume]
            for t, r in df.iterrows()
        ]
        return rows

    def fetch_ticker(self, symbol):
        return {"last": float(self.frames[symbol]["close"].iloc[-1])}


def _settings(tmp_path, **kw) -> Settings:
    market = MarketParams(symbols=("AAA/EUR",), fee_rate=0.001, slippage=0)
    return replace(
        Settings(),
        trading_mode="paper",
        paper_start_capital=100.0,
        market=market,
        db_path=tmp_path / "j.sqlite",
        bot_api_token="",
        **kw,
    )


def _entry_frame():
    """Série qui se termine exactement sur un signal d'achat."""
    from test_strategy_backtest import _trend_then_crash

    from tradingbot.indicators import add_indicators
    from tradingbot.strategy import generate_signals

    df = make_ohlcv(_trend_then_crash(), start="2020-01-01")
    sig = generate_signals(add_indicators(df))
    first_entry = sig.index[sig["entry"]][0]
    return df.loc[:first_entry]


def test_paper_broker_cycle(tmp_path):
    j = Journal(tmp_path / "j.sqlite")
    b = PaperBroker(j, 100.0, fee=0.001, slippage=0)
    pos = b.open_long("AAA/EUR", 0.5, 100.0, 94.0, 112.0, "2024-01-01T00:00:00+00:00")
    assert b.cash() == pytest.approx(100 - 50 - 0.05)
    candles = make_ohlcv([100, 105, 113], start="2024-01-01 04:00", spread=0.5)
    trade = b.sync_exits("AAA/EUR", candles)
    assert trade["reason"] == "take_profit"
    assert trade["pnl"] == pytest.approx(0.5 * 12 - 0.05 - 0.5 * 112 * 0.001)
    assert b.get_position("AAA/EUR") is None
    assert j.list_trades()[0]["reason"] == "take_profit"
    assert pos.stop_price == 94.0


def test_run_once_achete_puis_idempotent(tmp_path):
    frame = _entry_frame()
    # on ajoute une bougie « en cours » qui doit être ignorée
    fake = FakeExchange({"AAA/EUR": frame})
    settings = _settings(tmp_path)
    journal = Journal(settings.db_path)
    ext = make_ohlcv(
        np.append(frame["close"].values, frame["close"].iloc[-1]), start=str(frame.index[0])
    )
    ext.index = list(frame.index) + [pd.Timestamp.now(tz="UTC").floor("4h")]
    fake.frames["AAA/EUR"] = pd.concat([frame, ext.iloc[[-1]]])

    out = run_once(settings, journal, price_exchange=fake)
    assert out["signals"]["AAA/EUR"]["decision"] == "BUY"
    assert [e["type"] for e in out["events"]] == ["open"]
    assert len(out["positions"]) == 1
    # risque au stop <= 1 % du capital
    p = out["positions"][0]
    assert p["quantity"] * (p["entry_price"] - p["stop_price"]) <= 1.0 + 1e-6

    again = run_once(settings, journal, price_exchange=fake)
    assert again["events"] == []
    assert again["signals"]["AAA/EUR"]["already_processed"] is True


def test_run_once_coupe_circuit(tmp_path):
    frame = _entry_frame()
    settings = _settings(tmp_path)
    journal = Journal(settings.db_path)
    broker = build_broker(settings, journal)
    # position fictive énorme, puis capital au plus haut bien supérieur -> drawdown > 15 %
    broker.open_long("AAA/EUR", 0.5, 150.0, 1.0, 1000.0, frame.index[-1].isoformat())
    journal.set("peak_equity", 200.0)
    out = run_once(settings, journal, broker, FakeExchange({"AAA/EUR": frame}))
    assert out["halted"] is True
    assert any(e["type"] == "halt" for e in out["events"])
    assert out["positions"] == []


def test_live_refuse_sans_confirmation(tmp_path):
    settings = replace(_settings(tmp_path), trading_mode="live", live_confirmed=False)
    with pytest.raises(RuntimeError, match="LIVE_TRADING_CONFIRMED"):
        build_broker(settings, Journal(settings.db_path))


def test_api_token_et_resume(tmp_path, monkeypatch):
    from tradingbot import api

    settings = replace(_settings(tmp_path), bot_api_token="secret")
    monkeypatch.setattr(api, "get_settings", lambda: settings)
    client = TestClient(api.app)
    assert client.get("/health").json()["ok"] is True
    assert client.get("/status").status_code == 401
    r = client.get("/status", headers={"X-Bot-Token": "secret"})
    assert r.status_code == 200 and r.json()["equity"] == 100.0

    journal = Journal(settings.db_path)
    journal.set("halted", True)
    journal.set("peak_equity", 500.0)
    r = client.post("/resume", headers={"X-Bot-Token": "secret"})
    assert r.json()["halted"] is False
    assert journal.get("peak_equity") == pytest.approx(100.0)


def test_position_dataclass():
    p = Position("A", 1, 100, 90, 120, "x")
    assert p.risk_per_unit == 10
