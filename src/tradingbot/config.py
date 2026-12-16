"""Paramètres du bot : stratégie, gestion du risque et environnement.

Les valeurs de stratégie sont regroupées dans des dataclasses pour pouvoir les faire varier
facilement en backtest. Les secrets et le mode d'exécution viennent du fichier .env.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
REPORTS_DIR = PROJECT_ROOT / "reports"

load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class StrategyParams:
    """Paramètres de la stratégie de suivi de tendance."""

    ema_fast: int = 20
    ema_slow: int = 50
    ema_trend: int = 200
    rsi_period: int = 14
    rsi_min: float = 50.0
    rsi_max: float = 70.0
    atr_period: int = 14
    cross_lookback: int = 3  # le croisement EMA peut dater de 3 bougies au plus


@dataclass(frozen=True)
class RiskParams:
    """Paramètres de gestion du risque."""

    risk_per_trade: float = 0.01  # part du capital risquée par trade (1 %)
    atr_stop_mult: float = 2.0  # stop loss = entrée - 2 x ATR
    reward_risk: float = 2.0  # take profit = entrée + 2 x distance du stop
    max_drawdown: float = 0.15  # coupe-circuit : -15 % depuis le plus haut du capital
    max_position_pct: float = 0.95  # une position ne dépasse jamais 95 % du capital libre
    min_order_value: float = 5.0  # en dessous, on ne passe pas d'ordre (minimum plateforme)


@dataclass(frozen=True)
class MarketParams:
    """Marchés suivis."""

    symbols: tuple[str, ...] = ("BTC/EUR", "ETH/EUR")
    timeframe: str = "4h"
    fee_rate: float = 0.0026  # frais taker Kraken au niveau d'entrée (0,26 %)
    slippage: float = 0.0005  # glissement estimé à chaque exécution (0,05 %)


@dataclass(frozen=True)
class Settings:
    """Configuration complète, lue depuis l'environnement."""

    trading_mode: str = field(default_factory=lambda: os.getenv("TRADING_MODE", "paper"))
    exchange_id: str = field(default_factory=lambda: os.getenv("EXCHANGE_ID", "kraken"))
    history_exchange_id: str = field(
        default_factory=lambda: os.getenv("HISTORY_EXCHANGE_ID", "bitstamp")
    )
    api_key: str = field(default_factory=lambda: os.getenv("EXCHANGE_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("EXCHANGE_API_SECRET", ""))
    paper_start_capital: float = field(
        default_factory=lambda: float(os.getenv("PAPER_START_CAPITAL", "100"))
    )
    bot_api_token: str = field(default_factory=lambda: os.getenv("BOT_API_TOKEN", ""))
    live_confirmed: bool = field(
        default_factory=lambda: os.getenv("LIVE_TRADING_CONFIRMED", "NO").upper() == "YES"
    )
    strategy: StrategyParams = field(default_factory=StrategyParams)
    risk: RiskParams = field(default_factory=RiskParams)
    market: MarketParams = field(default_factory=MarketParams)
    db_path: Path = field(default_factory=lambda: _journal_path())


def _journal_path() -> Path:
    """Chemin du journal ; un chemin relatif part de la racine du projet."""
    path = Path(os.getenv("JOURNAL_PATH", "data/journal.sqlite"))
    return path if path.is_absolute() else PROJECT_ROOT / path


def get_settings() -> Settings:
    """Retourne la configuration courante (relue à chaque appel)."""
    return Settings()
