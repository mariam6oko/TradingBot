"""Exécution des ordres.

- PaperBroker : simulateur interne. Ordres fictifs exécutés aux vrais prix de la plateforme,
  avec frais et glissement. Aucun compte ni clé API nécessaire.
- CcxtBroker : ordres réels sur la plateforme (Kraken par défaut). Le stop loss est posé
  sur la plateforme (protection même si le bot est arrêté) ; le take profit est surveillé
  par le bot à chaque exécution. À valider avec une très petite somme avant tout usage.
"""

from __future__ import annotations

from typing import Protocol

import pandas as pd

from tradingbot.journal import Journal
from tradingbot.risk import Position, check_bracket


class Broker(Protocol):
    mode: str

    def cash(self) -> float: ...
    def get_position(self, symbol: str) -> Position | None: ...
    def open_long(
        self, symbol: str, quantity: float, price: float, stop: float, tp: float, opened_at: str
    ) -> Position: ...
    def close(self, symbol: str, price: float, reason: str, exit_time: str) -> dict: ...
    def sync_exits(self, symbol: str, candles: pd.DataFrame) -> dict | None: ...


def build_trade(pos: Position, exit_price: float, exit_fee: float, reason: str, exit_time: str):
    pnl = pos.quantity * exit_price - exit_fee - pos.quantity * pos.entry_price - pos.entry_fee
    initial_risk = pos.quantity * pos.risk_per_unit
    return {
        "symbol": pos.symbol,
        "entry_time": pos.opened_at,
        "exit_time": exit_time,
        "entry_price": pos.entry_price,
        "exit_price": exit_price,
        "quantity": pos.quantity,
        "pnl": pnl,
        "r_multiple": pnl / initial_risk if initial_risk > 0 else 0.0,
        "reason": reason,
    }


class PaperBroker:
    """Compte fictif persistant dans le journal SQLite."""

    mode = "paper"

    def __init__(self, journal: Journal, start_capital: float, fee: float, slippage: float):
        self.journal = journal
        self.fee = fee
        self.slippage = slippage
        if journal.get("paper_cash") is None:
            journal.set("paper_cash", start_capital)
            journal.set("peak_equity", start_capital)

    def cash(self) -> float:
        return float(self.journal.get("paper_cash"))

    def get_position(self, symbol: str) -> Position | None:
        return self.journal.get_position(symbol)

    def open_long(self, symbol, quantity, price, stop, tp, opened_at) -> Position:
        fill = price * (1 + self.slippage)
        fee = quantity * fill * self.fee
        cost = quantity * fill + fee
        if cost > self.cash() + 1e-9:
            raise ValueError("Cash insuffisant pour cet ordre")
        # on garde la même distance de stop / objectif par rapport au prix réellement obtenu
        shift = fill - price
        pos = Position(symbol, quantity, fill, stop + shift, tp + shift, opened_at, fee)
        self.journal.set("paper_cash", self.cash() - cost)
        self.journal.save_position(pos)
        return pos

    def _exit(self, pos: Position, fill: float, reason: str, exit_time: str) -> dict:
        exit_fee = pos.quantity * fill * self.fee
        self.journal.set("paper_cash", self.cash() + pos.quantity * fill - exit_fee)
        self.journal.delete_position(pos.symbol)
        trade = build_trade(pos, fill, exit_fee, reason, exit_time)
        self.journal.record_trade(self.mode, trade)
        return trade

    def close(self, symbol, price, reason, exit_time) -> dict:
        pos = self.get_position(symbol)
        if pos is None:
            raise ValueError(f"Aucune position ouverte sur {symbol}")
        return self._exit(pos, price * (1 - self.slippage), reason, exit_time)

    def sync_exits(self, symbol: str, candles: pd.DataFrame) -> dict | None:
        """Rejoue les bougies clôturées depuis l'entrée pour détecter stop / take profit."""
        pos = self.get_position(symbol)
        if pos is None:
            return None
        after = candles[candles.index > pd.Timestamp(pos.opened_at)]
        for t, row in after.iterrows():
            hit = check_bracket(pos, row["open"], row["high"], row["low"], self.slippage)
            if hit:
                return self._exit(pos, hit[1], hit[0], t.isoformat())
        return None


class CcxtBroker:
    """Ordres réels via ccxt. Utilisé uniquement en mode live, après confirmation explicite."""

    mode = "live"

    def __init__(self, exchange, journal: Journal, fee: float, quote: str = "EUR"):
        self.ex = exchange
        self.journal = journal
        self.fee = fee
        self.quote = quote

    def cash(self) -> float:
        return float(self.ex.fetch_balance()["free"].get(self.quote, 0.0))

    def get_position(self, symbol: str) -> Position | None:
        return self.journal.get_position(symbol)

    def _free_base(self, symbol: str) -> float:
        base = symbol.split("/")[0]
        return float(self.ex.fetch_balance()["free"].get(base, 0.0))

    def open_long(self, symbol, quantity, price, stop, tp, opened_at) -> Position:
        qty = float(self.ex.amount_to_precision(symbol, quantity))
        order = self.ex.create_order(symbol, "market", "buy", qty)
        order = self.ex.fetch_order(order["id"], symbol)
        fill = float(order.get("average") or price)
        filled = float(order.get("filled") or qty)
        fee = float((order.get("fee") or {}).get("cost") or filled * fill * self.fee)
        shift = fill - price
        stop, tp = stop + shift, tp + shift
        sell_qty = float(self.ex.amount_to_precision(symbol, min(filled, self._free_base(symbol))))
        stop_order = self.ex.create_order(
            symbol,
            "market",
            "sell",
            sell_qty,
            None,
            {"stopLossPrice": float(self.ex.price_to_precision(symbol, stop))},
        )
        pos = Position(symbol, sell_qty, fill, stop, tp, opened_at, fee)
        self.journal.save_position(pos, stop_order_id=stop_order["id"])
        return pos

    def _record(self, pos: Position, fill: float, fee: float | None, reason: str, t: str):
        exit_fee = fee if fee is not None else pos.quantity * fill * self.fee
        self.journal.delete_position(pos.symbol)
        trade = build_trade(pos, fill, exit_fee, reason, t)
        self.journal.record_trade(self.mode, trade)
        return trade

    def close(self, symbol, price, reason, exit_time) -> dict:
        pos = self.get_position(symbol)
        if pos is None:
            raise ValueError(f"Aucune position ouverte sur {symbol}")
        stop_id = self.journal.get_stop_order_id(symbol)
        if stop_id:
            self.ex.cancel_order(stop_id, symbol)
        qty = float(self.ex.amount_to_precision(symbol, min(pos.quantity, self._free_base(symbol))))
        order = self.ex.create_order(symbol, "market", "sell", qty)
        order = self.ex.fetch_order(order["id"], symbol)
        fill = float(order.get("average") or price)
        fee = (order.get("fee") or {}).get("cost")
        return self._record(pos, fill, float(fee) if fee is not None else None, reason, exit_time)

    def sync_exits(self, symbol: str, candles: pd.DataFrame) -> dict | None:
        pos = self.get_position(symbol)
        if pos is None:
            return None
        stop_id = self.journal.get_stop_order_id(symbol)
        if stop_id:
            order = self.ex.fetch_order(stop_id, symbol)
            if order.get("status") == "closed":
                fill = float(order.get("average") or pos.stop_price)
                fee = (order.get("fee") or {}).get("cost")
                t = order.get("datetime") or candles.index[-1].isoformat()
                fee = float(fee) if fee is not None else None
                return self._record(pos, fill, fee, "stop_loss", t)
        after = candles[candles.index > pd.Timestamp(pos.opened_at)]
        if not after.empty and after["high"].max() >= pos.take_profit_price:
            return self.close(
                symbol, pos.take_profit_price, "take_profit", after.index[-1].isoformat()
            )
        return None
