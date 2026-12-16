# CLAUDE.md — TradingBot

Complète `Projets-IA/CLAUDE.md`. Bot de trading crypto (swing, spot, sans levier) :
Python (ccxt, pandas, FastAPI, SQLite) + n8n pour la planification et les alertes Telegram.

## Repères

- Venv local : `.\.venv\Scripts\python.exe` (pas le venv partagé).
- Plateformes : Kraken (prix en direct / trading réel), Bitstamp (historique du backtest).
  **Pas de Binance** (choix du projet, contexte français).
- Mode par défaut : `paper` (simulateur interne). Le mode `live` exige
  `LIVE_TRADING_CONFIRMED=YES` : ne jamais l'activer ni passer d'ordre réel à la place de la propriétaire du compte.
- Les règles de stratégie et de risque vivent dans `config.py` ; `risk.py` et `strategy.py`
  sont partagés par le backtest et le bot en direct : garder cette unicité.
- Toute évolution de stratégie passe par le backtest avec période hors échantillon.

## Documentation Word (obligatoire)

Deux documents dans `docs/`, générés depuis `docs/src/*.md` par `python docs/build_docs.py` :
- `fonctionnelle.md` : sans code, notions de finance **détaillées** (définition, exemple
  chiffré, schéma si utile) ; toute nouvelle notion utilisée par le bot y est expliquée.
- `technique.md` : architecture, installation, modules, API, n8n, exploitation.

À la fin de chaque phase ou changement de comportement : mettre à jour les deux sources,
ajouter une ligne dans `docs/src/journal_modifications.md`, incrémenter `version` dans le
front matter, régénérer les .docx.

## Avant de terminer une tâche

1. `.\.venv\Scripts\python.exe -m pytest` et `.\.venv\Scripts\python.exe -m ruff check .`
2. Mettre à jour `README.md` et les deux docs Word.
