# TradingBot

Bot de trading crypto automatisé, écrit en Python et orchestré par n8n : **swing trading**
sur **BTC/EUR** et **ETH/EUR**, achat au comptant uniquement (**sans levier**), stop loss et
take profit à chaque trade, risque limité à 1 % du capital par trade, coupe-circuit à −15 %.
Il se teste d'abord sur **compte fictif** (simulateur interne branché sur les vrais prix).

> ⚠️ Projet d'apprentissage, pas un conseil en investissement. La stratégie de départ
> **perd de l'argent en backtest** : elle ne doit pas être utilisée en réel en l'état.

## Statut

| Phase | État |
|---|---|
| 1. Données et indicateurs | ✅ fait |
| 2. Stratégie, gestion du risque, backtest | ✅ fait (résultats ci-dessous) |
| 3. Paper trading (simulateur, journal, API) | ✅ prêt |
| 4. Automatisation n8n + alertes Telegram | ✅ prêt, à brancher |
| 5. Rodage sur compte fictif (4 à 8 semaines) | ⏳ à venir |
| 6. Réel avec une petite mise | ⛔ pas avant une stratégie validée |

## Fonctionnement

```
n8n (toutes les heures) ──► POST /run (API FastAPI)
   prix Kraken ─► indicateurs (EMA, RSI, ATR) ─► stratégie ─► gestion du risque
   ─► ordres (simulateur ou plateforme) ─► journal SQLite ─► alertes Telegram
```

**Stratégie (bougies de 4 h)** : achat si le prix est au-dessus de l'EMA 200, que l'EMA 20
vient de croiser l'EMA 50 et que le RSI est entre 50 et 70. Stop à 2 × ATR sous l'entrée,
objectif à 2 fois le risque, sortie anticipée si l'EMA 20 repasse sous l'EMA 50.

**Plateformes** : Kraken pour les prix en direct (et le réel, plus tard), Bitstamp pour
l'historique du backtest. Tout passe par [ccxt](https://github.com/ccxt/ccxt) : changer de
plateforme revient à changer une variable d'environnement.

## Résultats du backtest

Capital de départ 100 €, frais 0,26 % et glissement 0,05 % par ordre.

| | 2021–2024 (réglage) | 2025–2026 (hors échantillon) |
|---|---|---|
| Stratégie (4 h) | −10,3 % (drawdown max 15,3 %) | −6,6 % (drawdown max 11,6 %) |
| Acheter et garder | +346,9 % (drawdown 77 %) | −58,9 % (drawdown 67 %) |

La stratégie limite bien les pertes mais ne gagne pas : les frais absorbent son faible
avantage. L'analyse détaillée, y compris l'exploration de 32 variantes, est dans la
documentation fonctionnelle.

## Documentation

- [Documentation fonctionnelle](docs/Documentation_fonctionnelle.docx) : le bot, la stratégie
  et un cours détaillé sur les notions de finance utilisées (bougies, indicateurs, stop loss,
  taille de position, drawdown, backtest, cadre français…).
- [Documentation technique](docs/Documentation_technique.docx) : architecture, installation,
  modules, API, n8n, exploitation.

Les sources sont dans `docs/src/*.md` ; régénération : `.\.venv\Scripts\python.exe docs\build_docs.py`.

## Démarrage rapide (Windows)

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
| n8n | `cd n8n; docker compose up -d`, puis importer `n8n/workflow.json` |

Aucun compte de plateforme n'est nécessaire en mode paper. Le mode réel est bloqué tant que
`LIVE_TRADING_CONFIRMED=YES` n'est pas mis explicitement dans `.env`.

## Structure

```
src/tradingbot/   code du bot (données, indicateurs, stratégie, risque, broker, API…)
tests/            tests pytest (sans appel réseau)
docs/             documentations Word et leurs sources Markdown
n8n/              flux n8n et docker-compose
notebooks/        exploration (balayage de paramètres)
```

## Pourquoi pas de MCP ?

Le bot parle directement à l'API de la plateforme via `ccxt`. Un connecteur MCP ne servirait
qu'à ce que Claude consulte le bot (en lecture seule) : c'est prévu en option, plus tard.
