import pytest

from tradingbot.config import RiskParams
from tradingbot.risk import (
    Position,
    check_bracket,
    circuit_breaker_tripped,
    drawdown,
    position_size,
    stop_loss_price,
    take_profit_price,
)


def test_stop_et_take_profit():
    stop = stop_loss_price(100.0, atr_value=3.0, mult=2.0)
    assert stop == pytest.approx(94.0)
    assert take_profit_price(100.0, stop, reward_risk=2.0) == pytest.approx(112.0)


def test_taille_position_risque_1_pourcent():
    # capital 100 EUR, risque 1 % = 1 EUR ; stop à 6 EUR sous l'entrée -> 1/6 d'unité
    params = RiskParams(risk_per_trade=0.01, min_order_value=0)
    qty = position_size(100, 100, entry=100, stop=94, params=params, fee_rate=0)
    assert qty == pytest.approx(1 / 6)
    assert qty * (100 - 94) == pytest.approx(1.0)  # perte au stop = 1 EUR


def test_taille_position_frais_inclus():
    params = RiskParams(risk_per_trade=0.01, min_order_value=0)
    qty = position_size(100, 100, entry=100, stop=94, params=params, fee_rate=0.0026)
    loss = qty * (100 - 94) + 0.0026 * qty * (100 + 94)
    assert loss == pytest.approx(1.0)


def test_taille_position_plafonnee_au_cash():
    # stop très serré -> quantité théorique énorme, plafonnée : pas de levier
    params = RiskParams(risk_per_trade=0.01, max_position_pct=0.95, min_order_value=0)
    qty = position_size(100, 50, entry=100, stop=99.9, params=params, fee_rate=0)
    assert qty * 100 == pytest.approx(47.5)


def test_taille_position_trop_petite():
    params = RiskParams(min_order_value=5)
    assert position_size(10, 10, entry=100, stop=50, params=params) == 0.0


def test_taille_position_stop_invalide():
    params = RiskParams(min_order_value=0)
    assert position_size(100, 100, entry=100, stop=101, params=params) == 0.0


def _pos():
    return Position("BTC/EUR", 1.0, 100.0, 94.0, 112.0, "2024-01-01T00:00:00+00:00")


def test_bracket_stop_touche():
    assert check_bracket(_pos(), 99, 101, 93) == ("stop_loss", 94.0)


def test_bracket_gap_sous_le_stop():
    # ouverture déjà sous le stop : exécution au prix d'ouverture (pire que prévu)
    assert check_bracket(_pos(), 90, 91, 89) == ("stop_loss", 90.0)


def test_bracket_take_profit():
    assert check_bracket(_pos(), 105, 113, 104) == ("take_profit", 112.0)


def test_bracket_les_deux_touches_stop_prioritaire():
    assert check_bracket(_pos(), 100, 115, 90)[0] == "stop_loss"


def test_bracket_rien():
    assert check_bracket(_pos(), 100, 105, 97) is None


def test_coupe_circuit():
    params = RiskParams(max_drawdown=0.15)
    assert drawdown(85, 100) == pytest.approx(0.15)
    assert circuit_breaker_tripped(85, 100, params)
    assert not circuit_breaker_tripped(86, 100, params)
