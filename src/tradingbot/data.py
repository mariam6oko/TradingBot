"""Récupération des bougies OHLCV (Open, High, Low, Close, Volume) via ccxt.

- `fetch_history` : historique long, paginé, mis en cache en CSV dans data/ (pour le backtest).
- `fetch_recent` : dernières bougies, pour la décision en direct.
Seules les données publiques sont utilisées : aucune clé API n'est nécessaire ici.
"""

from __future__ import annotations

import time
from pathlib import Path

import ccxt
import pandas as pd

from tradingbot.config import DATA_DIR

COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def make_exchange(exchange_id: str, api_key: str = "", api_secret: str = "") -> ccxt.Exchange:
    """Crée un client ccxt avec limitation de débit activée."""
    exchange_class = getattr(ccxt, exchange_id)
    config: dict = {"enableRateLimit": True}
    if api_key:
        config["apiKey"] = api_key
        config["secret"] = api_secret
    return exchange_class(config)


def to_dataframe(rows: list[list[float]]) -> pd.DataFrame:
    """Convertit la liste brute ccxt en DataFrame indexé par date (UTC)."""
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.drop_duplicates("timestamp").set_index("timestamp").sort_index()
    return df.astype(float)


def drop_unclosed_candle(df: pd.DataFrame, timeframe: str, now: pd.Timestamp | None = None):
    """Retire la dernière bougie si elle n'est pas encore clôturée.

    On ne décide que sur des bougies terminées, sinon le signal peut changer d'ici la clôture.
    """
    if df.empty:
        return df
    now = now or pd.Timestamp.now(tz="UTC")
    duration = pd.Timedelta(ccxt.Exchange.parse_timeframe(timeframe), unit="s")
    if df.index[-1] + duration > now:
        return df.iloc[:-1]
    return df


def cache_path(exchange_id: str, symbol: str, timeframe: str) -> Path:
    return DATA_DIR / f"{exchange_id}_{symbol.replace('/', '-')}_{timeframe}.csv"


def fetch_history(
    exchange_id: str,
    symbol: str,
    timeframe: str,
    since: str,
    until: str | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """Télécharge l'historique entre `since` et `until` (dates ISO), avec cache CSV."""
    path = cache_path(exchange_id, symbol, timeframe)
    start = pd.Timestamp(since, tz="UTC")
    end = pd.Timestamp(until, tz="UTC") if until else pd.Timestamp.now(tz="UTC")

    if use_cache and path.exists():
        cached = pd.read_csv(path, index_col="timestamp", parse_dates=True)
        if cached.index.tz is None:
            cached.index = cached.index.tz_localize("UTC")
        if (
            not cached.empty
            and cached.index[0] <= start
            and cached.index[-1] >= end - pd.Timedelta(days=1)
        ):
            return cached.loc[start:end]

    exchange = make_exchange(exchange_id)
    step_ms = exchange.parse_timeframe(timeframe) * 1000
    cursor = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    rows: list[list[float]] = []
    while cursor < end_ms:
        batch = exchange.fetch_ohlcv(symbol, timeframe, since=cursor, limit=1000)
        if not batch:
            break
        rows.extend(batch)
        last = batch[-1][0]
        if last <= cursor:  # la plateforme ignore `since` : on évite une boucle infinie
            break
        cursor = last + step_ms
        time.sleep(exchange.rateLimit / 1000)

    df = to_dataframe(rows)
    df = drop_unclosed_candle(df, timeframe)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    return df.loc[start:end]


def fetch_recent(exchange: ccxt.Exchange, symbol: str, timeframe: str, limit: int = 300):
    """Dernières bougies clôturées (assez pour calculer une EMA 200)."""
    rows = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
    return drop_unclosed_candle(to_dataframe(rows), timeframe)
