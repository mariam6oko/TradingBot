"""Une exécution du bot : données -> indicateurs -> stratégie -> risque -> ordres.

Appelée toutes les 4 h par n8n (via l'API) ou à la main :
    python -m tradingbot.engine
Idempotente : relancée deux fois sur la même bougie, elle ne repasse pas d'ordre.
"""

from __future__ import annotations

import json

import pandas as pd

from tradingbot.broker import Broker, CcxtBroker, PaperBroker
from tradingbot.config import Settings, get_settings
from tradingbot.data import fetch_recent, make_exchange
from tradingbot.indicators import add_indicators
from tradingbot.journal import Journal, now_iso
from tradingbot.risk import (
    circuit_breaker_tripped,
    drawdown,
    position_size,
    stop_loss_price,
    take_profit_price,
)
from tradingbot.strategy import Signal, decide, generate_signals


def build_broker(settings: Settings, journal: Journal, exchange=None) -> Broker:
    """Choisit le broker selon TRADING_MODE, avec garde-fous pour le mode live."""
    if settings.trading_mode == "paper":
        return PaperBroker(
            journal,
            settings.paper_start_capital,
            settings.market.fee_rate,
            settings.market.slippage,
        )
    if settings.trading_mode == "live":
        if not settings.live_confirmed:
            raise RuntimeError("Mode live refusé : LIVE_TRADING_CONFIRMED doit valoir YES")
        if not (settings.api_key and settings.api_secret):
            raise RuntimeError("Mode live refusé : clés API manquantes dans .env")
        exchange = exchange or make_exchange(
            settings.exchange_id, settings.api_key, settings.api_secret
        )
        quote = settings.market.symbols[0].split("/")[1]
        return CcxtBroker(exchange, journal, settings.market.fee_rate, quote)
    raise ValueError(f"TRADING_MODE inconnu : {settings.trading_mode}")


def portfolio_status(broker: Broker, journal: Journal, prices: dict[str, float]) -> dict:
    positions = []
    value = 0.0
    for pos in journal.list_positions():
        price = prices.get(pos.symbol, pos.entry_price)
        value += pos.quantity * price
        positions.append(
            {
                "symbol": pos.symbol,
                "quantity": pos.quantity,
                "entry_price": round(pos.entry_price, 2),
                "stop_price": round(pos.stop_price, 2),
                "take_profit_price": round(pos.take_profit_price, 2),
                "last_price": round(price, 2),
                "unrealized_pnl": round(pos.quantity * (price - pos.entry_price), 2),
                "opened_at": pos.opened_at,
            }
        )
    cash = broker.cash()
    equity = cash + value
    stored_peak = journal.get("peak_equity")
    peak = max(float(stored_peak), equity) if stored_peak is not None else equity
    return {
        "mode": broker.mode,
        "time": now_iso(),
        "cash": round(cash, 2),
        "equity": round(equity, 2),
        "peak_equity": round(peak, 2),
        "drawdown_pct": round(100 * drawdown(equity, peak), 2),
        "halted": bool(journal.get("halted", False)),
        "positions": positions,
    }


def run_once(
    settings: Settings | None = None,
    journal: Journal | None = None,
    broker: Broker | None = None,
    price_exchange=None,
) -> dict:
    settings = settings or get_settings()
    journal = journal or Journal(settings.db_path)
    broker = broker or build_broker(settings, journal)
    price_exchange = price_exchange or make_exchange(settings.exchange_id)
    market, risk = settings.market, settings.risk
    events: list[dict] = []

    # 1) Données et signaux pour chaque paire
    frames: dict[str, pd.DataFrame] = {}
    for sym in market.symbols:
        candles = fetch_recent(price_exchange, sym, market.timeframe, limit=300)
        frames[sym] = generate_signals(
            add_indicators(candles, settings.strategy), settings.strategy
        )
    prices = {s: float(f["close"].iloc[-1]) for s, f in frames.items()}

    # 2) Sorties déclenchées depuis la dernière exécution (stop loss / take profit)
    for sym, frame in frames.items():
        trade = broker.sync_exits(sym, frame)
        if trade:
            events.append(journal.log_event("INFO", "close", _trade_msg(trade), sym))

    # 3) Coupe-circuit
    status = portfolio_status(broker, journal, prices)
    halted = status["halted"]
    if not halted and circuit_breaker_tripped(status["equity"], status["peak_equity"], risk):
        for pos in journal.list_positions():
            trade = broker.close(pos.symbol, prices[pos.symbol], "circuit_breaker", now_iso())
            events.append(journal.log_event("WARNING", "close", _trade_msg(trade), pos.symbol))
        journal.set("halted", True)
        halted = True
        events.append(
            journal.log_event(
                "CRITICAL",
                "halt",
                f"Coupe-circuit : baisse de {status['drawdown_pct']} % depuis le plus haut. "
                "Bot arrêté, aucune nouvelle position. Réactivation manuelle (POST /resume).",
            )
        )

    # 4) Décisions sur la dernière bougie clôturée (une seule fois par bougie)
    signals = {}
    for sym, frame in frames.items():
        last_t = frame.index[-1].isoformat()
        last = frame.iloc[-1]
        pos = broker.get_position(sym)
        decision = decide(frame, has_position=pos is not None)
        already_done = journal.get(f"last_candle:{sym}") == last_t
        signals[sym] = {
            "candle": last_t,
            "close": round(float(last["close"]), 2),
            "rsi": round(float(last["rsi"]), 1),
            "ema_fast": round(float(last["ema_fast"]), 2),
            "ema_slow": round(float(last["ema_slow"]), 2),
            "ema_trend": round(float(last["ema_trend"]), 2),
            "atr": round(float(last["atr"]), 2),
            "decision": decision.value,
            "already_processed": already_done,
        }
        if already_done or halted:
            continue
        if decision is Signal.SELL and pos:
            trade = broker.close(sym, prices[sym], "trend_exit", now_iso())
            events.append(journal.log_event("INFO", "close", _trade_msg(trade), sym))
        elif decision is Signal.BUY and pos is None:
            status = portfolio_status(broker, journal, prices)
            entry = prices[sym]
            stop = stop_loss_price(entry, float(last["atr"]), risk.atr_stop_mult)
            qty = position_size(status["equity"], broker.cash(), entry, stop, risk, market.fee_rate)
            if qty > 0:
                tp = take_profit_price(entry, stop, risk.reward_risk)
                new = broker.open_long(sym, qty, entry, stop, tp, last_t)
                msg = (
                    f"ACHAT {sym} : {new.quantity:.6f} à {new.entry_price:.2f} "
                    f"(stop {new.stop_price:.2f}, objectif {new.take_profit_price:.2f})"
                )
                events.append(journal.log_event("INFO", "open", msg, sym))
            else:
                events.append(
                    journal.log_event(
                        "INFO", "skip", "Signal d'achat ignoré : ordre trop petit", sym
                    )
                )
        journal.set(f"last_candle:{sym}", last_t)

    # 5) Capital
    status = portfolio_status(broker, journal, prices)
    journal.set("peak_equity", status["peak_equity"])
    journal.record_equity(broker.mode, status["equity"], status["cash"])
    return {**status, "signals": signals, "events": events}


def _trade_msg(trade: dict) -> str:
    labels = {
        "stop_loss": "STOP LOSS",
        "take_profit": "TAKE PROFIT",
        "trend_exit": "SORTIE TENDANCE",
        "circuit_breaker": "COUPE-CIRCUIT",
    }
    sign = "+" if trade["pnl"] >= 0 else ""
    return (
        f"{labels.get(trade['reason'], trade['reason'])} {trade['symbol']} : vendu à "
        f"{trade['exit_price']:.2f}, résultat {sign}{trade['pnl']:.2f} "
        f"({sign}{trade['r_multiple']:.2f} R)"
    )


if __name__ == "__main__":
    print(json.dumps(run_once(), indent=2, ensure_ascii=False))
