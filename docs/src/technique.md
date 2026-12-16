---
title: TradingBot — Documentation technique
subtitle: Architecture, installation, modules et exploitation
version: 0.1.1
---

# Vue d'ensemble

## Architecture

```
n8n (Docker) ── toutes les heures (:02) ──► POST http://host.docker.internal:8000/run
                                               │  en-tête X-Bot-Token
                                    FastAPI (tradingbot.api)
                                               │
                                    tradingbot.engine.run_once
   data ──► indicators ──► strategy ──► risk ──► broker (PaperBroker | CcxtBroker)
                                               │
                                    journal SQLite (data/journal.sqlite)
                                               │
                        réponse JSON (état + événements) ──► n8n ──► Telegram
n8n ── chaque soir à 20 h ──► GET /status ──► récap Telegram
```

## Choix techniques

| Choix | Pourquoi |
|---|---|
| Python 3.14, venv local `.venv` | dépendances propres au projet, versions figées |
| `ccxt` | API unifiée pour 100+ plateformes : changer de plateforme = changer `EXCHANGE_ID` |
| Kraken (trading) / Bitstamp (historique) | Kraken : paires EUR, régulé en Europe ; son API OHLC ne renvoie que 720 bougies, d'où Bitstamp pour l'historique long |
| Indicateurs en pandas | pas de dépendance binaire (TA-Lib) ; formules testées |
| Simulateur interne (PaperBroker) | Kraken n'a pas de testnet au comptant ; simulation sur vrais prix, frais et glissement compris |
| FastAPI | API minimale appelée par n8n, documentation automatique sur `/docs` |
| SQLite | un fichier, aucune installation, suffisant pour un bot mono-utilisateur |
| n8n | planification, gestion d'erreur et alertes sans code ; le calcul reste en Python (testable) |
| Exécution horaire, décision par bougie 4 h | les stops/objectifs sont vérifiés plus souvent ; l'idempotence évite les doublons d'ordres |

# Installation

## Prérequis

- Python 3.12+ (testé en 3.14), Git, Docker Desktop (pour n8n).
- Un compte Telegram (pour les alertes).
- Aucun compte de plateforme n'est nécessaire en mode paper.

## Mise en place

```
cd <dossier-du-projet>\TradingBot
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env      # puis éditer .env
```

## Variables d'environnement (.env)

| Variable | Défaut | Rôle |
|---|---|---|
| `TRADING_MODE` | `paper` | `paper` (simulateur) ou `live` (ordres réels) |
| `EXCHANGE_ID` | `kraken` | plateforme de trading et de prix en direct (identifiant ccxt) |
| `HISTORY_EXCHANGE_ID` | `bitstamp` | plateforme pour l'historique du backtest |
| `EXCHANGE_API_KEY` / `EXCHANGE_API_SECRET` | vide | clés API, mode live uniquement, **sans droit de retrait** |
| `PAPER_START_CAPITAL` | `100` | capital fictif initial (EUR) |
| `BOT_API_TOKEN` | `change-moi` | jeton exigé dans l'en-tête `X-Bot-Token` |
| `LIVE_TRADING_CONFIRMED` | `NO` | doit valoir `YES` pour autoriser le mode live |
| `JOURNAL_PATH` | `data/journal.sqlite` | fichier du journal ; en utiliser un autre pour le réel |

Le fichier `.env` est ignoré par Git. Ne jamais y mettre de clé avec droit de retrait.

# Organisation du code

## Arborescence

```
src/tradingbot/
  config.py      paramètres (dataclasses) + lecture du .env
  data.py        bougies OHLCV via ccxt, cache CSV (data/)
  indicators.py  SMA, EMA, RSI, ATR, MACD
  strategy.py    signaux entry / exit_signal, décision BUY / SELL / HOLD
  risk.py        Position, stop, take profit, taille de position, coupe-circuit
  broker.py      PaperBroker (simulateur) et CcxtBroker (réel)
  journal.py     persistance SQLite
  engine.py      une exécution complète (run_once)
  backtest.py    simulation historique + rapport
  api.py         API FastAPI
tests/           pytest (36 tests)
n8n/             workflow.json, docker-compose.yml
docs/            documentation Word et sources (docs/src/*.md)
data/            cache des prix et journal SQLite (non versionné)
reports/         graphiques et CSV des backtests (non versionné)
```

## config.py

Trois dataclasses figées, modifiables en backtest via `dataclasses.replace` :

- `StrategyParams` : `ema_fast=20`, `ema_slow=50`, `ema_trend=200`, `rsi_period=14`, `rsi_min=50`, `rsi_max=70`, `atr_period=14`, `cross_lookback=3`.
- `RiskParams` : `risk_per_trade=0.01`, `atr_stop_mult=2`, `reward_risk=2`, `max_drawdown=0.15`, `max_position_pct=0.95`, `min_order_value=5`.
- `MarketParams` : `symbols=("BTC/EUR", "ETH/EUR")`, `timeframe="4h"`, `fee_rate=0.0026`, `slippage=0.0005`.

`Settings` regroupe tout et lit le `.env` ; `get_settings()` la reconstruit à chaque appel.

## data.py

- `make_exchange(id, key, secret)` : client ccxt avec `enableRateLimit`.
- `fetch_history(exchange_id, symbol, timeframe, since, until)` : téléchargement paginé (1 000 bougies par requête), arrêt si la plateforme ignore `since`, cache `data/<exchange>_<paire>_<tf>.csv`.
- `fetch_recent(exchange, symbol, timeframe, limit=300)` : dernières bougies (300 suffisent pour l'EMA 200).
- `drop_unclosed_candle` : retire la bougie en cours ; toutes les décisions portent sur des bougies clôturées.

## indicators.py

| Fonction | Formule |
|---|---|
| `ema(s, n)` | `ewm(span=n, adjust=False)`, valeurs masquées avant n bougies |
| `rsi(close, n)` | Wilder : moyennes `ewm(alpha=1/n)` des hausses et baisses ; 100 si aucune baisse, 50 si aucun mouvement |
| `atr(df, n)` | Wilder sur le vrai range = le plus grand de H−L, abs(H−Cprec), abs(L−Cprec) |
| `macd(close)` | EMA12 − EMA26, signal EMA9, histogramme |
| `add_indicators(df, params)` | ajoute `ema_fast`, `ema_slow`, `ema_trend`, `rsi`, `atr`, `macd*` |

## strategy.py

`generate_signals` ajoute deux colonnes booléennes :

- `entry` = indicateurs prêts ∧ `close > ema_trend` ∧ `ema_fast > ema_slow` ∧ croisement haussier dans les `cross_lookback` dernières bougies ∧ `rsi_min ≤ rsi ≤ rsi_max`.
- `exit_signal` = croisement baissier de `ema_fast` sous `ema_slow`.

`decide(df, has_position)` renvoie `Signal.BUY`, `SELL` ou `HOLD` pour la dernière bougie.

## risk.py

- `Position` : symbole, quantité, prix d'entrée, stop, objectif, date d'ouverture, frais d'entrée.
- `stop_loss_price(entry, atr, mult)` = `entry − mult × atr`.
- `take_profit_price(entry, stop, rr)` = `entry + rr × (entry − stop)`.
- `position_size(equity, cash, entry, stop, params, fee)` : `qty = equity × risk / ((entry − stop) + fee × (entry + stop))`, plafonnée à `cash × max_position_pct / (1 + fee)`, 0 si valeur < `min_order_value`.
- `check_bracket(pos, open, high, low, slippage)` : stop prioritaire si les deux niveaux sont touchés dans la même bougie (hypothèse prudente) ; en cas de gap, exécution au prix d'ouverture.
- `circuit_breaker_tripped(equity, peak, params)` : `1 − equity/peak ≥ max_drawdown`.

Ces fonctions sont partagées par le backtest et le bot en direct.

## broker.py

Interface commune (`Protocol Broker`) : `cash()`, `get_position()`, `open_long()`, `close()`, `sync_exits()`.

**PaperBroker** : cash stocké dans le journal (`paper_cash`). Achat au prix × (1 + glissement), vente au prix × (1 − glissement), frais `fee_rate` sur chaque côté. Le stop et l'objectif sont décalés du glissement d'entrée pour garder la même distance. `sync_exits` rejoue les bougies clôturées postérieures à l'entrée avec `check_bracket`.

**CcxtBroker** (live) : ordre d'achat au marché, puis ordre `stop-loss` posé sur la plateforme (`params={"stopLossPrice": …}`), identifiant stocké dans `positions.stop_order_id`. `sync_exits` vérifie si l'ordre stop est exécuté, sinon vend au marché si le plus haut d'une bougie clôturée a atteint l'objectif. `close` annule le stop puis vend au marché. Les quantités sont arrondies à la précision de la plateforme et plafonnées au solde réellement disponible (frais prélevés en crypto). **Non testé en conditions réelles : à valider avec une très petite somme en phase 6.**

## journal.py

Base `data/journal.sqlite`, créée automatiquement.

| Table | Colonnes | Contenu |
|---|---|---|
| `state` | key, value (JSON) | `paper_cash`, `peak_equity`, `halted`, `last_candle:<paire>` |
| `positions` | symbol, quantity, entry_price, stop_price, take_profit_price, opened_at, entry_fee, stop_order_id | positions ouvertes |
| `trades` | id, mode, symbol, entry_time, exit_time, entry_price, exit_price, quantity, pnl, r_multiple, reason | trades clôturés (base pour la fiscalité) |
| `equity` | ts, mode, equity, cash | une ligne par exécution |
| `events` | ts, level, type, symbol, message | journal des actions et alertes |

Valeurs de `reason` : `stop_loss`, `take_profit`, `trend_exit`, `circuit_breaker`.

## engine.py : déroulé d'une exécution

1. Pour chaque paire : 300 dernières bougies clôturées de Kraken, indicateurs, signaux.
2. `sync_exits` : stops et objectifs touchés depuis la dernière exécution.
3. Calcul du capital ; si drawdown ≥ 15 % : clôture de tout, `halted = true`, événement `CRITICAL`.
4. Pour chaque paire, si la bougie n'a pas déjà été traitée (`last_candle:<paire>`) et que le bot n'est pas arrêté : sortie de tendance ou entrée (taille, stop, objectif).
5. Mise à jour du plus haut, enregistrement du capital, réponse JSON.

`build_broker` refuse le mode live si `LIVE_TRADING_CONFIRMED ≠ YES` ou si les clés manquent. Exécution manuelle : `python -m tradingbot.engine`.

# API

Lancement : `.\.venv\Scripts\python.exe -m uvicorn tradingbot.api:app --host 0.0.0.0 --port 8000`. Documentation interactive : http://localhost:8000/docs.

| Méthode | Chemin | Jeton | Rôle |
|---|---|---|---|
| GET | `/health` | non | le bot répond, mode courant |
| POST | `/run` | oui | une exécution complète ; 500 avec le détail en cas d'erreur |
| GET | `/status` | oui | capital, positions (prix actuels), 10 derniers trades |
| POST | `/resume` | oui | réactive après coupe-circuit ; le plus haut repart du capital actuel |

Exemple de réponse de `/run` (extrait) :

```
{
  "mode": "paper", "cash": 71.42, "equity": 100.0, "peak_equity": 100.0,
  "drawdown_pct": 0.0, "halted": false,
  "positions": [{"symbol": "BTC/EUR", "quantity": 0.000475, "entry_price": 60030.0,
                 "stop_price": 58230.0, "take_profit_price": 63630.0, ...}],
  "signals": {"BTC/EUR": {"candle": "2026-12-16T08:00:00+00:00", "close": 60000.0,
              "rsi": 58.1, "decision": "BUY", "already_processed": false}, ...},
  "events": [{"level": "INFO", "type": "open", "symbol": "BTC/EUR",
              "message": "ACHAT BTC/EUR : 0.000475 à 60030.00 (stop 58230.00, objectif 63630.00)"}]
}
```

# Backtest

Commande : `.\.venv\Scripts\python.exe -m tradingbot.backtest [--since 2021-01-01] [--until 2024-12-31] [--oos-until AAAA-MM-JJ] [--capital 100]`.

- Deux périodes : réglage (`since` → `until`) puis hors échantillon (`until` + 1 jour → `oos-until` ou aujourd'hui).
- 60 jours d'historique supplémentaire avant chaque période pour « chauffer » l'EMA 200.
- Portefeuille unique, cash partagé, 1 position max par paire.
- À chaque bougie : (1) stop/objectif via `check_bracket` sur high/low, puis sortie de tendance à la clôture ; (2) coupe-circuit ; (3) entrées à la clôture.
- Hypothèses : exécution à la clôture de la bougie de signal, frais 0,26 %, glissement 0,05 %, stop prioritaire en cas d'ambiguïté. Les positions encore ouvertes à la fin sont clôturées au dernier prix (`end_of_test`).
- Sorties : métriques en console, `reports/backtest_<période>.png`, `reports/trades_<période>.csv`.

Le balayage de paramètres utilisé pour l'exploration est dans `notebooks/sweep_parametres.py`.

# n8n

## Démarrage

```
cd n8n
docker compose up -d
```

Ouvrir http://localhost:5678, créer le compte local, puis importer `n8n/workflow.json` (menu Workflows → Import from file).

## Nœuds du flux

| Nœud | Type | Configuration |
|---|---|---|
| Toutes les heures | Schedule (cron `2 * * * *`) | 2 min après chaque heure, les bougies 4 h Kraken se ferment à 0 h, 4 h, 8 h… UTC |
| Lancer le bot (/run) | HTTP Request POST | `http://host.docker.internal:8000/run`, identifiant « Header Auth » ; sortie d'erreur activée |
| Des événements ? | IF | `events.length > 0` |
| Mettre en forme l'alerte | Code (JS) | construit le message |
| Telegram : alerte trade | Telegram | message |
| Telegram : erreur du bot | Telegram | reçoit les erreurs des deux appels HTTP |
| Chaque soir à 20h | Schedule (cron `0 20 * * *`) | fuseau Europe/Paris |
| Lire le statut (/status) | HTTP Request GET | même identifiant |
| Mettre en forme le récap / Telegram : récap | Code + Telegram | récap quotidien |

## Identifiants à créer dans n8n

1. **Header Auth** nommé « TradingBot token » : nom `X-Bot-Token`, valeur = `BOT_API_TOKEN` du `.env`.
2. **Telegram API** nommé « Telegram TradingBot » : créer un bot avec @BotFather, coller le jeton.
3. Dans les 3 nœuds Telegram, remplacer `REMPLACER_PAR_TON_CHAT_ID` par ton identifiant de conversation (envoyer un message au bot, puis lire `chat.id` sur `https://api.telegram.org/bot<jeton>/getUpdates`).
4. Activer le flux.

# Qualité

```
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format .
```

Couverture des tests : indicateurs (valeurs calculées à la main), risque (taille de position, frais, plafonds, stop/objectif, gaps), stratégie, backtest (cohérence du capital, coupe-circuit), simulateur, idempotence de `run_once`, refus du mode live, jeton et `/resume` de l'API. Aucun test n'appelle le réseau (fausse plateforme).

# Exploitation

- **Lancer le bot** : la commande uvicorn ci-dessus, dans un terminal laissé ouvert, ou via une tâche planifiée Windows au démarrage. Le PC doit rester allumé (sinon : petit serveur ou VPS, à prévoir avant le réel).
- **Logs** : table `events` du journal, sortie uvicorn, historique des exécutions dans n8n.
- **Redémarrage** : sans risque, tout l'état est en SQLite ; l'idempotence empêche les doubles ordres.
- **Remettre le compte fictif à zéro** : arrêter le bot, supprimer `data/journal.sqlite`.
- **Après un coupe-circuit** : analyser les trades, puis `POST /resume` avec le jeton.
- **Documentation** : `python docs/build_docs.py` régénère les deux fichiers Word à partir de `docs/src/*.md`.

# Passage paper → réel (phase 6)

1. Choisir la plateforme et vérifier son agrément (AMF / MiCA).
2. Créer des clés API avec droits **consultation + trading uniquement**, jamais retrait ; restreindre par adresse IP si possible.
3. Ajuster `fee_rate` à la grille réelle et relancer le backtest.
4. Utiliser un journal séparé (`JOURNAL_PATH=data/journal_live.sqlite`) pour ne pas mélanger fictif et réel.
5. Dans `.env` : `TRADING_MODE=live`, clés, `LIVE_TRADING_CONFIRMED=YES`.
6. Commencer avec une très petite somme et vérifier manuellement le premier ordre et le stop posé sur la plateforme.
