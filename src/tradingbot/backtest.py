"""Backtest : rejoue la stratégie sur l'historique, avec frais et glissement.

Simulation d'un portefeuille unique (cash partagé entre les paires, 1 position max par paire),
bougie par bougie, avec les mêmes fonctions que le bot en direct (strategy.py, risk.py).

Usage :
    python -m tradingbot.backtest                       # période par défaut + hors échantillon
    python -m tradingbot.backtest --since 2022-01-01 --until 2024-12-31
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from tradingbot.config import (
    REPORTS_DIR,
    MarketParams,
    RiskParams,
    StrategyParams,
    get_settings,
)
from tradingbot.indicators import add_indicators
from tradingbot.risk import (
    Position,
    check_bracket,
    circuit_breaker_tripped,
    position_size,
    stop_loss_price,
    take_profit_price,
)
from tradingbot.strategy import generate_signals

WARMUP = pd.Timedelta(days=60)  # historique supplémentaire pour « chauffer » l'EMA 200


@dataclass
class Trade:
    symbol: str
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_price: float
    exit_price: float
    quantity: float
    pnl: float  # gain/perte net de frais
    r_multiple: float  # gain exprimé en multiples du risque initial
    reason: str


@dataclass
class BacktestResult:
    equity: pd.Series
    trades: list[Trade]
    start_capital: float
    buy_and_hold: pd.Series
    halted_at: pd.Timestamp | None = None
    metrics: dict = field(default_factory=dict)


def run_backtest(
    data: dict[str, pd.DataFrame],
    start_capital: float = 100.0,
    strategy: StrategyParams | None = None,
    risk: RiskParams | None = None,
    market: MarketParams | None = None,
    start: pd.Timestamp | None = None,
) -> BacktestResult:
    """Simule la stratégie sur des DataFrames OHLCV (un par paire).

    `start` : date de début du trading (les bougies avant servent au calcul des indicateurs).
    """
    strategy = strategy or StrategyParams()
    risk = risk or RiskParams()
    market = market or MarketParams()
    fee, slip = market.fee_rate, market.slippage

    frames = {s: generate_signals(add_indicators(df, strategy), strategy) for s, df in data.items()}
    index = sorted(set().union(*(f.index for f in frames.values())))
    if start is not None:
        index = [t for t in index if t >= start]

    cash = start_capital
    positions: dict[str, Position] = {}
    last_close: dict[str, float] = {}
    trades: list[Trade] = []
    equity_curve: list[tuple[pd.Timestamp, float]] = []
    peak = start_capital
    halted_at = None

    def close_position(sym: str, t: pd.Timestamp, price: float, reason: str) -> None:
        nonlocal cash
        pos = positions.pop(sym)
        proceeds = pos.quantity * price
        exit_fee = proceeds * fee
        cash += proceeds - exit_fee
        pnl = proceeds - exit_fee - pos.quantity * pos.entry_price - pos.entry_fee
        initial_risk = pos.quantity * pos.risk_per_unit
        trades.append(
            Trade(
                symbol=sym,
                entry_time=pd.Timestamp(pos.opened_at),
                exit_time=t,
                entry_price=pos.entry_price,
                exit_price=price,
                quantity=pos.quantity,
                pnl=pnl,
                r_multiple=pnl / initial_risk if initial_risk > 0 else 0.0,
                reason=reason,
            )
        )

    for t in index:
        # 1) Positions ouvertes : stop / take profit pendant la bougie, puis sortie de tendance
        for sym in list(positions):
            frame = frames[sym]
            if t not in frame.index:
                continue
            row = frame.loc[t]
            hit = check_bracket(positions[sym], row["open"], row["high"], row["low"], slip)
            if hit:
                close_position(sym, t, hit[1], hit[0])
            elif row["exit_signal"]:
                close_position(sym, t, row["close"] * (1 - slip), "trend_exit")

        for sym, frame in frames.items():
            if t in frame.index:
                last_close[sym] = frame.at[t, "close"]

        equity = cash + sum(p.quantity * last_close[s] for s, p in positions.items())
        peak = max(peak, equity)

        # 2) Coupe-circuit : on liquide tout et on arrête de trader
        if halted_at is None and circuit_breaker_tripped(equity, peak, risk):
            for sym in list(positions):
                close_position(sym, t, last_close[sym] * (1 - slip), "circuit_breaker")
            halted_at = t
            equity = cash

        # 3) Nouvelles entrées à la clôture
        if halted_at is None:
            for sym, frame in frames.items():
                if sym in positions or t not in frame.index or not frame.at[t, "entry"]:
                    continue
                row = frame.loc[t]
                entry = row["close"] * (1 + slip)
                stop = stop_loss_price(entry, row["atr"], risk.atr_stop_mult)
                qty = position_size(equity, cash, entry, stop, risk, fee)
                if qty <= 0:
                    continue
                entry_fee = qty * entry * fee
                cash -= qty * entry + entry_fee
                positions[sym] = Position(
                    symbol=sym,
                    quantity=qty,
                    entry_price=entry,
                    stop_price=stop,
                    take_profit_price=take_profit_price(entry, stop, risk.reward_risk),
                    opened_at=t.isoformat(),
                    entry_fee=entry_fee,
                )

        equity = cash + sum(p.quantity * last_close[s] for s, p in positions.items())
        equity_curve.append((t, equity))

    # Clôture comptable des positions restantes au dernier prix
    if index:
        for sym in list(positions):
            close_position(sym, index[-1], last_close[sym] * (1 - slip), "end_of_test")
        equity_curve[-1] = (index[-1], cash)

    equity_series = pd.Series(dict(equity_curve), name="equity", dtype=float)
    bh = buy_and_hold(frames, equity_series.index, start_capital, fee)
    result = BacktestResult(equity_series, trades, start_capital, bh, halted_at)
    result.metrics = compute_metrics(result)
    return result


def buy_and_hold(frames, index, capital: float, fee: float) -> pd.Series:
    """Référence : capital réparti à parts égales, acheté au début et gardé."""
    if len(index) == 0:
        return pd.Series(dtype=float)
    closes = pd.DataFrame({s: f["close"] for s, f in frames.items()}).reindex(index).ffill()
    closes = closes.bfill()
    weights = capital / len(frames) * (1 - fee)
    return (closes / closes.iloc[0] * weights).sum(axis=1)


def max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    return float((1 - equity / equity.cummax()).max())


def compute_metrics(result: BacktestResult) -> dict:
    eq, trades = result.equity, result.trades
    pnls = np.array([t.pnl for t in trades])
    wins, losses = pnls[pnls > 0], pnls[pnls <= 0]
    final = float(eq.iloc[-1]) if not eq.empty else result.start_capital
    days = (eq.index[-1] - eq.index[0]).days if len(eq) > 1 else 0
    years = days / 365.25 if days else 0
    total_return = final / result.start_capital - 1
    bh_final = float(result.buy_and_hold.iloc[-1]) if not result.buy_and_hold.empty else 0
    return {
        "periode": f"{eq.index[0]:%Y-%m-%d} -> {eq.index[-1]:%Y-%m-%d}" if len(eq) else "",
        "capital_depart": round(result.start_capital, 2),
        "capital_final": round(final, 2),
        "rendement_total_pct": round(100 * total_return, 2),
        "rendement_annualise_pct": round(100 * ((1 + total_return) ** (1 / years) - 1), 2)
        if years > 0 and final > 0
        else 0.0,
        "drawdown_max_pct": round(100 * max_drawdown(eq), 2),
        "nb_trades": len(trades),
        "taux_reussite_pct": round(100 * len(wins) / len(trades), 1) if trades else 0.0,
        "gain_moyen": round(float(wins.mean()), 2) if len(wins) else 0.0,
        "perte_moyenne": round(float(losses.mean()), 2) if len(losses) else 0.0,
        "esperance_par_trade": round(float(pnls.mean()), 3) if trades else 0.0,
        "r_moyen": round(float(np.mean([t.r_multiple for t in trades])), 2) if trades else 0.0,
        "profit_factor": round(float(wins.sum() / -losses.sum()), 2)
        if len(losses) and losses.sum() < 0
        else None,
        "acheter_garder_pct": round(100 * (bh_final / result.start_capital - 1), 2)
        if bh_final
        else 0.0,
        "acheter_garder_drawdown_pct": round(100 * max_drawdown(result.buy_and_hold), 2),
        "coupe_circuit": f"{result.halted_at:%Y-%m-%d}" if result.halted_at else "non",
        "sorties": pd.Series([t.reason for t in trades]).value_counts().to_dict() if trades else {},
    }


def load_data(symbols, timeframe: str, since: str, until: str | None) -> dict[str, pd.DataFrame]:
    from tradingbot.data import fetch_history

    settings = get_settings()
    warm_start = (pd.Timestamp(since) - WARMUP).strftime("%Y-%m-%d")
    return {
        s: fetch_history(settings.history_exchange_id, s, timeframe, warm_start, until)
        for s in symbols
    }


def save_report(result: BacktestResult, name: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(result.equity.index, result.equity.values, label="Stratégie", color="#1f6feb")
    ax.plot(
        result.buy_and_hold.index,
        result.buy_and_hold.values,
        label="Acheter et garder",
        color="#8b949e",
        linestyle="--",
    )
    ax.set_title(f"Évolution du capital — {name}")
    ax.set_ylabel("Capital (EUR)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / f"backtest_{name}.png", dpi=120)
    plt.close(fig)
    pd.DataFrame([asdict(t) for t in result.trades]).to_csv(
        REPORTS_DIR / f"trades_{name}.csv", index=False
    )


def print_metrics(name: str, metrics: dict) -> None:
    print(f"\n=== {name} ===")
    for k, v in metrics.items():
        print(f"  {k:<28} {v}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest de la stratégie")
    parser.add_argument("--since", default="2021-01-01", help="début de la période de réglage")
    parser.add_argument("--until", default="2024-12-31", help="fin de la période de réglage")
    parser.add_argument(
        "--oos-until",
        default=None,
        help="fin de la période hors échantillon (défaut : aujourd'hui)",
    )
    parser.add_argument("--capital", type=float, default=None)
    args = parser.parse_args()

    settings = get_settings()
    capital = args.capital or settings.paper_start_capital
    market = settings.market
    data = load_data(market.symbols, market.timeframe, args.since, args.oos_until)

    periods = {
        "reglage": (args.since, args.until),
        "hors_echantillon": (
            (pd.Timestamp(args.until) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
            args.oos_until,
        ),
    }
    for name, (since, until) in periods.items():
        start = pd.Timestamp(since, tz="UTC")
        end = pd.Timestamp(until, tz="UTC") if until else None
        sliced = {s: df.loc[start - WARMUP : end] for s, df in data.items()}
        result = run_backtest(
            sliced, capital, settings.strategy, settings.risk, market, start=start
        )
        print_metrics(name, result.metrics)
        save_report(result, name)
    print(f"\nRapports (graphiques + trades CSV) dans {REPORTS_DIR}")


if __name__ == "__main__":
    main()
