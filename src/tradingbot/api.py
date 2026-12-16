"""API HTTP du bot, appelée par n8n.

Lancement :
    uvicorn tradingbot.api:app --host 0.0.0.0 --port 8000

Endpoints (en-tête X-Bot-Token obligatoire si BOT_API_TOKEN est défini) :
- GET  /health   vérification que le bot répond
- POST /run      une exécution complète (décisions + ordres)
- GET  /status   capital, positions, derniers trades (sans passer d'ordre)
- POST /resume   réactive le bot après un coupe-circuit (action manuelle volontaire)
"""

from __future__ import annotations

import secrets

from fastapi import Depends, FastAPI, Header, HTTPException

from tradingbot.config import get_settings
from tradingbot.data import make_exchange
from tradingbot.engine import build_broker, portfolio_status, run_once
from tradingbot.journal import Journal

app = FastAPI(title="TradingBot", version="0.1.0")


def check_token(x_bot_token: str | None = Header(default=None)) -> None:
    expected = get_settings().bot_api_token
    if expected and not (x_bot_token and secrets.compare_digest(x_bot_token, expected)):
        raise HTTPException(status_code=401, detail="Jeton invalide")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "mode": get_settings().trading_mode}


@app.post("/run", dependencies=[Depends(check_token)])
def run() -> dict:
    try:
        return run_once()
    except Exception as exc:  # renvoyé à n8n pour alerte
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.get("/status", dependencies=[Depends(check_token)])
def status() -> dict:
    settings = get_settings()
    journal = Journal(settings.db_path)
    broker = build_broker(settings, journal)
    prices = current_prices(settings, [p.symbol for p in journal.list_positions()])
    return {**portfolio_status(broker, journal, prices), "last_trades": journal.list_trades(10)}


def current_prices(settings, symbols: list[str]) -> dict[str, float]:
    """Derniers prix de la plateforme ; en cas d'échec, on garde le prix d'entrée."""
    prices: dict[str, float] = {}
    if not symbols:
        return prices
    try:
        exchange = make_exchange(settings.exchange_id)
        for sym in symbols:
            prices[sym] = float(exchange.fetch_ticker(sym)["last"])
    except Exception:  # réseau indisponible : statut quand même renvoyé
        pass
    return prices


@app.post("/resume", dependencies=[Depends(check_token)])
def resume() -> dict:
    settings = get_settings()
    journal = Journal(settings.db_path)
    broker = build_broker(settings, journal)
    prices = current_prices(settings, [p.symbol for p in journal.list_positions()])
    # le plus haut repart du capital actuel, sinon le coupe-circuit se redéclencherait aussitôt
    journal.set("peak_equity", None)
    equity = portfolio_status(broker, journal, prices)["equity"]
    journal.set("peak_equity", equity)
    journal.set("halted", False)
    journal.log_event("WARNING", "resume", "Bot réactivé manuellement après coupe-circuit")
    return {"ok": True, "halted": False}
