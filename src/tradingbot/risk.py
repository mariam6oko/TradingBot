"""Gestion du risque : stop loss, take profit, taille de position, coupe-circuit.

Ces fonctions sont partagées par le backtest et par le bot en direct, pour que les deux
appliquent exactement les mêmes règles.
"""

from __future__ import annotations

from dataclasses import dataclass

from tradingbot.config import RiskParams


@dataclass
class Position:
    """Position longue ouverte."""

    symbol: str
    quantity: float
    entry_price: float
    stop_price: float
    take_profit_price: float
    opened_at: str  # date ISO de la bougie d'entrée
    entry_fee: float = 0.0

    @property
    def risk_per_unit(self) -> float:
        return self.entry_price - self.stop_price


def stop_loss_price(entry: float, atr_value: float, mult: float) -> float:
    """Stop placé à `mult` fois l'ATR sous le prix d'entrée."""
    return entry - mult * atr_value


def take_profit_price(entry: float, stop: float, reward_risk: float) -> float:
    """Objectif placé à `reward_risk` fois la distance du stop au-dessus de l'entrée."""
    return entry + reward_risk * (entry - stop)


def position_size(
    equity: float,
    cash: float,
    entry: float,
    stop: float,
    params: RiskParams,
    fee_rate: float = 0.0,
) -> float:
    """Quantité à acheter pour que toucher le stop coûte au plus `risk_per_trade` du capital.

    Perte si le stop est touché, par unité : (entrée - stop) + frais d'achat et de vente.
    La valeur de la position est plafonnée au cash disponible (pas de levier).
    Retourne 0 si l'ordre serait trop petit pour être accepté par la plateforme.
    """
    if entry <= 0 or stop <= 0 or stop >= entry:
        return 0.0
    risk_amount = equity * params.risk_per_trade
    loss_per_unit = (entry - stop) + fee_rate * (entry + stop)
    quantity = risk_amount / loss_per_unit
    max_value = cash * params.max_position_pct / (1 + fee_rate)
    quantity = min(quantity, max_value / entry)
    if quantity * entry < params.min_order_value:
        return 0.0
    return quantity


def check_bracket(
    position: Position, open_: float, high: float, low: float, slippage: float = 0.0
) -> tuple[str, float] | None:
    """Vérifie si une bougie a touché le stop ou le take profit.

    Hypothèse prudente : si la bougie touche les deux, on considère que le stop est passé
    en premier. En cas d'écart d'ouverture (gap), l'exécution se fait au prix d'ouverture.
    Retourne (motif, prix d'exécution) ou None.
    """
    if low <= position.stop_price:
        price = min(open_, position.stop_price) * (1 - slippage)
        return "stop_loss", price
    if high >= position.take_profit_price:
        price = max(open_, position.take_profit_price)
        return "take_profit", price
    return None


def drawdown(equity: float, peak: float) -> float:
    """Baisse relative du capital depuis son plus haut (0.15 = -15 %)."""
    if peak <= 0:
        return 0.0
    return max(0.0, 1 - equity / peak)


def circuit_breaker_tripped(equity: float, peak: float, params: RiskParams) -> bool:
    """Vrai si la baisse depuis le plus haut atteint le seuil maximal autorisé."""
    return drawdown(equity, peak) >= params.max_drawdown
