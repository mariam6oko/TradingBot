"""Génère les schémas pédagogiques de la documentation fonctionnelle (docs/img/)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

IMG = Path(__file__).parent / "img"
UP, DOWN, GREY = "#2da44e", "#cf222e", "#57606a"


def _save(fig, name: str) -> None:
    IMG.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(IMG / name, dpi=150)
    plt.close(fig)


def candle_anatomy() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7, 4))
    for ax, (o, c, h, low, color, title) in zip(
        axes,
        [
            (100, 110, 114, 97, UP, "Bougie haussière"),
            (110, 100, 113, 96, DOWN, "Bougie baissière"),
        ],
        strict=True,
    ):
        ax.vlines(0, low, h, color=GREY, linewidth=2)
        ax.add_patch(plt.Rectangle((-0.25, min(o, c)), 0.5, abs(c - o), color=color))
        for y, label in [(h, "Plus haut (High)"), (low, "Plus bas (Low)")]:
            ax.annotate(
                label,
                (0.05, y),
                (0.55, y),
                va="center",
                fontsize=8,
                arrowprops={"arrowstyle": "-", "color": GREY},
            )
        ax.annotate(
            "Ouverture (Open)",
            (0.25, o),
            (0.55, o),
            va="center",
            fontsize=8,
            arrowprops={"arrowstyle": "-", "color": GREY},
        )
        ax.annotate(
            "Clôture (Close)",
            (0.25, c),
            (0.55, c),
            va="center",
            fontsize=8,
            fontweight="bold",
            arrowprops={"arrowstyle": "-", "color": GREY},
        )
        ax.set_xlim(-1, 1.8)
        ax.set_ylim(93, 117)
        ax.set_title(title, fontsize=10)
        ax.axis("off")
    _save(fig, "bougie.png")


def trade_example() -> None:
    rng = np.random.default_rng(3)
    x = np.arange(60)
    price = 100 + np.concatenate([np.zeros(20), np.cumsum(rng.normal(0.35, 0.9, 40))])
    price[:20] += rng.normal(0, 0.6, 20)
    entry_i, entry = 20, 100.0
    stop, tp = 94.0, 112.0
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(x, price, color="#1f6feb", label="Prix")
    ax.axhline(tp, color=UP, linestyle="--")
    ax.axhline(entry, color=GREY, linestyle=":")
    ax.axhline(stop, color=DOWN, linestyle="--")
    ax.fill_between(x[entry_i:], entry, tp, color=UP, alpha=0.08)
    ax.fill_between(x[entry_i:], stop, entry, color=DOWN, alpha=0.08)
    ax.text(1, tp + 0.4, "Take profit 112 € (+12 € = 2 R)", color=UP, fontsize=9)
    ax.text(1, entry + 0.4, "Entrée 100 €", color=GREY, fontsize=9)
    ax.text(1, stop - 1.3, "Stop loss 94 € (-6 € = 1 R)", color=DOWN, fontsize=9)
    ax.scatter([entry_i], [entry], color="black", zorder=5)
    hit = next((i for i in range(entry_i, 60) if price[i] >= tp), None)
    if hit:
        ax.scatter([hit], [tp], color=UP, zorder=5)
        ax.annotate(
            "Objectif atteint : vente",
            (hit, tp),
            (hit - 18, tp + 3),
            fontsize=9,
            arrowprops={"arrowstyle": "->"},
        )
    ax.set_ylim(90, 120)
    ax.set_xlabel("Bougies")
    ax.set_ylabel("Prix (€)")
    ax.set_title("Exemple de trade : stop loss, take profit et ratio gain/risque 2:1")
    _save(fig, "trade_exemple.png")


def ema_rsi_example() -> None:
    rng = np.random.default_rng(7)
    n = 260
    trend = np.concatenate(
        [np.linspace(100, 130, 120), np.linspace(130, 118, 50), np.linspace(118, 150, 90)]
    )
    close = trend + rng.normal(0, 1.3, n)

    def ema(s, p):
        out, a = np.empty_like(s), 2 / (p + 1)
        out[0] = s[0]
        for i in range(1, len(s)):
            out[i] = a * s[i] + (1 - a) * out[i - 1]
        return out

    delta = np.diff(close, prepend=close[0])
    gain, loss = np.clip(delta, 0, None), np.clip(-delta, 0, None)
    ag, al = ema(gain, 27), ema(loss, 27)  # alpha 1/14 = span 27
    rsi = 100 - 100 / (1 + ag / np.maximum(al, 1e-9))
    fig, (a1, a2) = plt.subplots(
        2, 1, figsize=(8, 5.5), sharex=True, gridspec_kw={"height_ratios": [3, 1.4]}
    )
    a1.plot(close, color="#8b949e", linewidth=1, label="Prix de clôture")
    a1.plot(ema(close, 20), color="#1f6feb", label="EMA 20 (rapide)")
    a1.plot(ema(close, 50), color="#bf8700", label="EMA 50 (lente)")
    a1.plot(ema(close, 200), color="#8250df", linestyle="--", label="EMA 200 (tendance)")
    a1.legend(fontsize=8, loc="upper left")
    a1.set_title("Moyennes mobiles et RSI")
    rsi[:30] = np.nan  # période de démarrage du calcul
    a2.plot(rsi, color="#1f6feb")
    a2.axhspan(50, 70, color=UP, alpha=0.1)
    a2.axhline(70, color=DOWN, linestyle="--", linewidth=0.8)
    a2.axhline(30, color=UP, linestyle="--", linewidth=0.8)
    a2.text(2, 72, "surachat (> 70)", fontsize=8, color=DOWN)
    a2.text(2, 52, "zone d'entrée du bot (50-70)", fontsize=8, color=UP)
    a2.set_ylim(0, 100)
    a2.set_ylabel("RSI 14")
    _save(fig, "ema_rsi.png")


def drawdown_example() -> None:
    eq = np.array([100, 104, 108, 103, 99, 95, 97, 102, 110, 106, 112])
    peak = np.maximum.accumulate(eq)
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.plot(eq, marker="o", color="#1f6feb", label="Capital")
    ax.plot(peak, color=GREY, linestyle=":", label="Plus haut atteint")
    ax.fill_between(range(len(eq)), eq, peak, color=DOWN, alpha=0.15)
    ax.annotate(
        "Drawdown max : 108 -> 95 = -12 %",
        (5, 95),
        (5.5, 99),
        fontsize=9,
        arrowprops={"arrowstyle": "->"},
    )
    ax.set_ylabel("Capital (€)")
    ax.set_title("Drawdown : baisse depuis le plus haut")
    ax.legend(fontsize=8)
    _save(fig, "drawdown.png")


def main() -> None:
    candle_anatomy()
    trade_example()
    ema_rsi_example()
    drawdown_example()


if __name__ == "__main__":
    main()
