# TradingBot

Bot de trading crypto automatisé, en **swing trading** sur **BTC/EUR** et **ETH/EUR** :
achat seulement (spot, **sans levier**), stop loss et take profit à chaque trade, risque limité
à 1 % du capital par trade, coupe-circuit à −15 %. Testé d'abord sur **compte fictif**.

> Outil d'apprentissage, pas un conseil en investissement. La stratégie de départ **perd de
> l'argent en backtest** (voir la documentation fonctionnelle) : ne pas passer en réel en l'état.

## Documentation

- [Documentation fonctionnelle](docs/Documentation_fonctionnelle.docx) : le bot, la stratégie
  et un cours détaillé sur les notions de finance.
- [Documentation technique](docs/Documentation_technique.docx) : architecture, installation,
  modules, API, n8n, exploitation.

Régénération après modification de `docs/src/*.md` : `.\.venv\Scripts\python.exe docs\build_docs.py`

## Démarrage rapide

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
```

| Action | Commande |
|---|---|
| Tests | `.\.venv\Scripts\python.exe -m pytest` |
| Lint | `.\.venv\Scripts\python.exe -m ruff check .` |
| Backtest | `.\.venv\Scripts\python.exe -m tradingbot.backtest` |
| Une exécution du bot (paper) | `.\.venv\Scripts\python.exe -m tradingbot.engine` |
| API pour n8n | `.\.venv\Scripts\python.exe -m uvicorn tradingbot.api:app --host 0.0.0.0 --port 8000` |
| n8n | `cd n8n; docker compose up -d` puis importer `n8n/workflow.json` |

## Architecture

```
n8n (toutes les heures) -> POST /run -> données (Kraken) -> indicateurs -> stratégie
  -> gestion du risque -> ordres (simulateur ou plateforme) -> journal SQLite -> alertes Telegram
```

## Pourquoi pas de MCP ?

Le bot parle directement à l'API de la plateforme via `ccxt` ; un MCP ne servirait qu'à ce que
Claude consulte le bot (lecture seule), prévu en option à la fin.
