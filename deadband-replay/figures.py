#!/usr/bin/env python3
"""Figures and animations for the deadband post. Charts use replay.py's signals; the
tool animations use a small made-up signal. All are generated, not Ignition screens.

  pip install matplotlib pillow
  python3 figures.py ../../content/deadband-replay-1s-signals/img
"""
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import animation

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, "..", "..", "infra"))
import replay  # noqa: E402
from figcheck import checked_save, check  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
import textwrap  # noqa: E402
import csv  # noqa: E402
import matplotlib.ticker  # noqa: E402
import matplotlib.lines  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "img"
os.makedirs(OUT, exist_ok=True)
INK, INK2, GRID, RAW = "#191919", "#666666", "#e6e6e6", "#b8b8b8"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
plt.rcParams.update({"font.size": 11, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "figure.dpi": 100,
                     "savefig.dpi": 160, "axes.axisbelow": True, "savefig.bbox": "tight", "font.family": "DejaVu Sans"})

sig = replay.signals()
kettle = sig["kettle_temp_F"]
W0, W1 = 3600, 3600 + 1800  # a 30-minute window, one heating cycle
t_min = [(t - W0) / 60 for t in range(W0, W1)]
win = kettle[W0:W1]


def stored_in_window(rec):
    before = [v for t, v in rec if t < W0]
    head = [(0.0, before[-1])] if before else []
    return head + [((t - W0) / 60, v) for t, v in rec if W0 <= t < W1]


def save(fig, name):
    checked_save(fig, os.path.join(OUT, name), facecolor="white")
    plt.close(fig)


# 1. The problem: every second is a stored row. Left: the 30-minute view. Right: 2 minutes, one dot per second.
Z0 = 600  # zoom starts 10 minutes into the window
fig, (ax, az) = plt.subplots(1, 2, figsize=(11, 3.6), gridspec_kw={"width_ratios": [1.5, 1]})
ax.plot(t_min, win, color=BLUE, lw=0.7)
ax.axvspan(Z0 / 60, (Z0 + 120) / 60, color=ORANGE, alpha=0.15, lw=0)
ax.text((Z0 + 60) / 60, 178.75, "zoomed\nat right", ha="center", va="bottom", fontsize=8.5, color=INK2)
ax.set_xlabel("minutes")
ax.set_ylabel("kettle temperature (°F)")
ax.set_title("30 minutes: 1,800 values", loc="left", color=INK, fontsize=11)
zs = [t / 60 for t in range(Z0, Z0 + 120)]
az.plot(zs, win[Z0:Z0 + 120], "-o", color=BLUE, lw=0.8, ms=3)
az.set_xlabel("minutes")
az.set_title("Shaded 2 minutes: one dot per second", loc="left", color=INK, fontsize=11)
fig.tight_layout()
save(fig, "fig1-every-second.png")

# 2. The levers as line charts: what each setting does to the same 10 minutes of the kettle
import levers  # noqa: E402
Z0, ZN = W0 + 600, 600                  # 10 minutes, starting 10 minutes into the window
zr = kettle[Z0:Z0 + ZN]
zt = [i / 60 for i in range(ZN)]
INF = 10 ** 9


def held(rec, n):
    """Step line of what is held between kept points, plus the kept points (times in minutes)."""
    xs = [t / 60 for t, _ in rec] + [(n - 1) / 60]
    ys = [v for _, v in rec] + [rec[-1][1]]
    return xs, ys


def local(rec):
    """Kept points inside the window, plus the value held from before it (drawn from minute 0, no dot)."""
    before = [(t, v) for t, v in rec if t < Z0]
    inside = [(t - Z0, v) for t, v in rec if Z0 <= t < Z0 + ZN]
    return inside, (before[-1][1] if before else None)


panels = [
    ("Every 1-second read", ([(i, v) for i, v in enumerate(zr)], None), "dots"),
    ("Deadband 0.5 °F", local(levers.discrete_full(kettle, 0.5)), "step"),
    ("Deadband, analog style", local(replay.analog(kettle, 0.5, 900)), "line"),
    ("Deadband, checked every 15 s", local(levers.discrete_full(kettle, 0.5, every=15)), "step"),
]
fig, axs = plt.subplots(2, 2, figsize=(11, 6.6), sharex=True, sharey=True)
for ax, (title, (rec, carry), kind) in zip(axs.flatten(), panels):
    ax.plot(zt, zr, color=RAW, lw=0.9)
    ax.set_ylim(178.8, 181.3); ax.set_xlim(0, 10)
    rec_draw = ([(0, carry)] if carry is not None else []) + rec
    if kind == "dots":
        ax.plot([t / 60 for t, _ in rec], [v for _, v in rec], "-o", color=BLUE, lw=0.8, ms=1.8)
    elif kind == "line":
        ax.plot([t / 60 for t, _ in rec_draw], [v for _, v in rec_draw], "-", color=ORANGE, lw=2)
        ax.plot([t / 60 for t, _ in rec], [v for _, v in rec], "o", color=ORANGE, ms=6)
    else:
        xs, ys = held(rec_draw, ZN)
        ax.step(xs, ys, where="post", color=BLUE, lw=2)
        ax.plot([t / 60 for t, _ in rec], [v for _, v in rec], "o", color=BLUE, ms=5)
    ax.set_title(f"{title}: {len(rec)} rows", loc="left", fontsize=12, color=INK)
for ax in axs[:, 0]:
    ax.set_ylabel("°F")
for ax in axs[1]:
    ax.set_xlabel("minutes")
fig.tight_layout()
save(fig, "fig2-ignition-levers.png")


# Tool animations: one made-up signal, each tool shown against the naive version it fixes
DT = 0.5
TT = [i * DT for i in range(181)]  # 90 s
_r = __import__("random").Random(7)
_n, _x = [], 0.0
for _ in TT:
    _x = 0.6 * _x + 0.9 * math.sqrt(1 - 0.6 ** 2) * _r.gauss(0, 1)
    _n.append(_x)
SIG = [round(53.5 + 3.5 * math.sin(2 * math.pi * t / 90 - math.pi / 2) + _n[i] + (5.0 if 11 <= t < 12.5 else 0.0), 1)
       for i, t in enumerate(TT)]
OFF_Y, ON_Y = 45.6, 47.2


def toggles(out):
    return sum(1 for a, b in zip(out, out[1:]) if a != b)


def tool_anim(name, panels, footer):
    """panels: list of (title_fn(k), kind, data, extra). kind 'store' -> data = kept indexes; 'output' -> on/off list."""
    fig, axs = plt.subplots(len(panels), 1, figsize=(8, 5.6), sharex=True)
    arts = []
    for ax, (title, kind, data, extra) in zip(axs, panels):
        ax.set_xlim(0, TT[-1]); ax.set_ylim(44.5, 59.5)
        ax.set_ylabel("value")
        raw, = ax.plot([], [], color=RAW, lw=1.2)
        for y, style in extra.get("lines", []):
            ax.axhline(y, color=ORANGE, lw=1.1, ls="--")
        if kind == "store":
            dots, = ax.plot([], [], "o", color=BLUE, ms=4)
            out = None
        else:
            dots = None
            out, = ax.step([], [], where="post", color=AQUA, lw=2)
            ax.text(0.5, OFF_Y - 0.2, "output", fontsize=8.5, color=INK2, va="top")
        ttl = ax.set_title("", loc="left", fontsize=10.5, color=INK)
        arts.append((ax, title, kind, data, raw, dots, out, ttl))
    axs[-1].set_xlabel("seconds")
    fig.text(0.01, 0.01, footer, fontsize=8.5, color=INK2, va="bottom")

    def frame(k):
        for ax, title, kind, data, raw, dots, out, ttl in arts:
            raw.set_data(TT[:k + 1], SIG[:k + 1])
            if kind == "store":
                idx = [i for i in data if i <= k]
                dots.set_data([TT[i] for i in idx], [SIG[i] for i in idx])
            else:
                out.set_data(TT[:k + 1], [ON_Y if v else OFF_Y for v in data[:k + 1]])
            ttl.set_text(title(k))
        return []

    frame(len(TT) - 1)  # lay out with the longest titles in place
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    check(fig, name)
    frames = list(range(0, len(TT), 2)) + [len(TT) - 1] * 24
    animation.FuncAnimation(fig, frame, frames=frames).save(
        os.path.join(OUT, name), writer=animation.PillowWriter(fps=15), dpi=80)
    plt.close(fig)


def stored(db):
    keep = [0]
    for i in range(1, len(SIG)):
        if abs(SIG[i] - SIG[keep[-1]]) >= db and abs(SIG[i] - SIG[keep[-1]]) > 1e-9:
            keep.append(i)
    return keep


on_any, db1 = stored(1e-9), stored(1.0)
tool_anim("anim-tool-deadband.gif", [
    (lambda k: f"Store on any change: {sum(i <= k for i in on_any)} rows", "store", on_any, {}),
    (lambda k: f"1.0 deadband: {sum(i <= k for i in db1)} rows", "store", db1, {}),
], "Generated animation (made-up signal), not an Ignition screen. Dots are stored rows.")

single = [v > 54 for v in SIG]
hyst, st = [], False
for v in SIG:
    st = True if v > 55 else False if v < 53 else st
    hyst.append(st)
tool_anim("anim-tool-hysteresis.gif", [
    (lambda k: f"One setpoint (on above 54): output switched {toggles(single[:k + 1])} times", "output", single, {"lines": [(54, "")]}),
    (lambda k: f"Hysteresis (on above 55, off below 53): switched {toggles(hyst[:k + 1])} times", "output", hyst, {"lines": [(55, ""), (53, "")]}),
], "Generated animation (made-up signal), not an Ignition screen. Green line: the output.")

delay, run = [], 0.0
for v in SIG:
    run = run + DT if v > 54 else 0.0
    delay.append(run >= 3.0)
tool_anim("anim-tool-ondelay.gif", [
    (lambda k: f"No delay: output switched {toggles(single[:k + 1])} times", "output", single, {"lines": [(54, "")]}),
    (lambda k: f"3 s on-delay: switched {toggles(delay[:k + 1])} times, the 1.5 s blip is ignored", "output", delay, {"lines": [(54, "")]}),
], "Generated animation (made-up signal), not an Ignition screen. Green line: the output.")
print("tool toggles: single", toggles(single), "hyst", toggles(hyst), "delay", toggles(delay), "rows", len(on_any), len(db1))

# 3. Trials: three deadbands on the same 30 minutes
fig, axs = plt.subplots(1, 3, figsize=(11, 3.4), sharey=True)
for a, db in zip(axs, (0.2, 0.5, 1.0)):
    rec = replay.discrete(kettle, db, 900)
    pts = stored_in_window(rec)
    a.plot(t_min, win, color=RAW, lw=0.8)
    xs = [p[0] for p in pts] + [30]; ys = [p[1] for p in pts] + [pts[-1][1]]
    a.step(xs, ys, where="post", color=BLUE, lw=1.8)
    a.set_title(f"{db} °F deadband: {sum(1 for t_, _ in rec if W0 <= t_ < W1)} values kept", loc="left", fontsize=10.5, color=INK)
    a.set_xlabel("minutes")
axs[0].set_ylabel("kettle temperature (°F)")
from matplotlib.lines import Line2D  # noqa: E402
fig.legend([Line2D([], [], color=RAW, lw=0.8), Line2D([], [], color=BLUE, lw=1.8)],
           ["raw 1-second values", "what history keeps (discrete)"], loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.02))
fig.tight_layout(rect=(0, 0.08, 1, 1))
save(fig, "fig3-three-deadbands.png")

# 4. Result: kept % per signal at 2.5x noise
rows = list(csv.DictReader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.csv"))))
names = {"kettle_temp_F": "Kettle temperature", "tank_level_pct": "Tank level", "flow_gpm": "Pump flow",
         "pressure_psi": "Line pressure", "motor_current_A": "Motor current", "ph": "pH"}
sel = [r for r in rows if r["style"] == "discrete" and abs(float(r["deadband"]) / float(r["noise_sigma"]) - 2.5) < 1e-9]
sel.sort(key=lambda r: float(r["kept_pct"]))
fig, ax = plt.subplots(figsize=(8, 3.6))
ys = range(len(sel))
ax.barh(list(ys), [float(r["kept_pct"]) for r in sel], color=BLUE, height=0.55)
for y, r in zip(ys, sel):
    ax.text(float(r["kept_pct"]) + 0.2, y, f'{float(r["kept_pct"]):.1f}%', va="center", color=INK, fontsize=10)
ax.set_yticks(list(ys), [names[r["signal"]] for r in sel])
ax.set_xlabel("share of 1-second values kept (%)")
top = max(float(r["kept_pct"]) for r in sel)
ax.set_xlim(0, math.ceil(top * 1.25))
ax.grid(axis="y", visible=False)
ax.set_title(f"Deadband at 2.5x the noise: every signal kept under {math.ceil(top)}%", loc="left", color=INK, fontsize=12)
fig.tight_layout()
save(fig, "fig4-kept-per-signal.png")

# 5. Discrete vs analog on the same window at 0.5 F
fig, axs = plt.subplots(1, 2, figsize=(11, 3.4), sharey=True)
for a, style, col in zip(axs, ("discrete", "analog"), (BLUE, ORANGE)):
    rec = (replay.discrete if style == "discrete" else replay.analog)(kettle, 0.5, 900)
    pts = stored_in_window(rec)
    a.plot(t_min, win, color=RAW, lw=0.8)
    if style == "discrete":
        xs = [p[0] for p in pts] + [30]; ys2 = [p[1] for p in pts] + [pts[-1][1]]
        a.step(xs, ys2, where="post", color=col, lw=1.8)
    else:
        a.plot([p[0] for p in pts], [p[1] for p in pts], "-o", color=col, lw=1.8, ms=3)
    a.set_title(f"{style}: {sum(1 for t_, _ in rec if W0 <= t_ < W1)} values kept", loc="left", fontsize=10.5, color=INK)
    a.set_xlabel("minutes")
axs[0].set_ylabel("kettle temperature (°F)")
fig.tight_layout()
save(fig, "fig5-discrete-vs-analog.png")

# 5b. Forum test: a steady 1-hour ramp, discrete vs analog at 0.5
ramp = [round(0.01 * t, 2) for t in range(3600)]
fig, axs = plt.subplots(1, 2, figsize=(11, 3.4), sharey=True)
for a, style, col in zip(axs, ("discrete", "analog"), (BLUE, ORANGE)):
    rec = (replay.discrete if style == "discrete" else replay.analog)(ramp, 0.5, 900)
    a.plot([t / 60 for t in range(3600)], ramp, color=RAW, lw=3)
    if style == "discrete":
        xs = [t / 60 for t, _ in rec] + [60]; ys2 = [v for _, v in rec] + [rec[-1][1]]
        a.step(xs, ys2, where="post", color=col, lw=1.6)
    else:
        a.plot([t / 60 for t, _ in rec], [v for _, v in rec], "-o", color=col, lw=1.6, ms=5)
    a.set_title(f"{style}: {len(rec)} rows in 1 hour", loc="left", fontsize=10.5, color=INK)
    a.set_xlabel("minutes")
axs[0].set_ylabel("value")
fig.tight_layout()
save(fig, "fig6-ramp.png")

# 7-10. Lever trials, from levers_results.csv (run levers.py first)
LR = list(csv.DictReader(open(os.path.join(HERE, "levers_results.csv"))))


def lv(trial, signal, setting, metric):
    return float(next(r["value"] for r in LR if r["trial"] == trial and r["signal"] == signal
                      and r["setting"] == setting and r["metric"] == metric))


# 7. Min time vs periodic sampling on the kettle: rows vs error
opts = [("T7", "on change, discrete 2.5x", "On Change", BLUE),
        ("T5", "discrete 2.5x, min 15 s", "min time 15 s", ORANGE),
        ("T5", "discrete 2.5x, min 60 s", "min time 60 s", ORANGE),
        ("T7", "periodic 5 s, discrete 2.5x", "Periodic 5 s", AQUA),
        ("T7", "periodic 15 s, discrete 2.5x", "Periodic 15 s", AQUA)]
fig, ax = plt.subplots(figsize=(8, 3.8))
for trial, setting, label, col in opts:
    x = lv(trial, "kettle_temp_F", setting, "rows_per_day"); y = lv(trial, "kettle_temp_F", setting, "max_err_10s_avg")
    ax.plot(x, y, "o", color=col, ms=9)
    ax.annotate(label, (x, y), xytext=(8, 4), textcoords="offset points", fontsize=9.5, color=INK)
ax.set_xlabel("rows per day (kettle, 0.5 °F deadband)")
ax.set_ylabel("worst 10-s average error (°F)")
ax.set_xlim(0, 5000); ax.set_ylim(0.2, 1.15)
ax.set_title("Fewer rows always costs accuracy; Periodic cost less than min time", loc="left", color=INK, fontsize=11.5)
fig.tight_layout()
save(fig, "fig7-min-vs-periodic.png")

# 8. Max time sets the floor on a steady tag
mx = [60, 300, 900, 3600]
fig, ax = plt.subplots(figsize=(8, 3.2))
vals8 = [lv("T6", "pressure_psi", f"discrete 2.0 psi, max {m} s", "rows_per_day") for m in mx]
ax.bar(range(4), vals8, color=BLUE, width=0.55)
for i, v in enumerate(vals8):
    ax.text(i, v + 25, f"{int(v):,}", ha="center", color=INK, fontsize=10)
ax.set_xticks(range(4), ["1 min", "5 min", "15 min", "1 hour"])
ax.set_xlabel("max time between samples")
ax.set_ylabel("rows per day")
ax.set_ylim(0, 1650); ax.grid(axis="x", visible=False)
ax.set_title("A steady tag stores only the max-time rows", loc="left", color=INK, fontsize=12)
fig.tight_layout()
save(fig, "fig8-max-time.png")

# 9. Quality flapping vs a well-set deadband
fig, ax = plt.subplots(figsize=(8, 2.6))
q = lv("T8", "any", "quality flips every 5 s", "rows_per_day")
k25 = lv("T2", "kettle_temp_F", "discrete 2.5x noise", "rows_per_day")
ax.barh([1, 0], [k25, q], color=[BLUE, ORANGE], height=0.5)
ax.set_yticks([1, 0], ["kettle, 0.5 °F deadband", "quality flipping every 5 s"])
for y, v in ((1, k25), (0, q)):
    ax.text(v + 250, y, f"{int(v):,}", va="center", color=INK, fontsize=10)
ax.set_xlim(0, 20500); ax.set_xlabel("rows per day"); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
ax.set_title("Quality changes are stored whatever the deadband", loc="left", color=INK, fontsize=12)
fig.tight_layout()
save(fig, "fig9-quality.png")

# 10. The recipe on all six signals
names2 = ["Kettle temperature", "Tank level", "Pump flow", "Line pressure", "Motor current", "pH"]
keys = ["kettle_temp_F", "tank_level_pct", "flow_gpm", "pressure_psi", "motor_current_A", "ph"]
base = [lv("T1", k, "on any change", "rows_per_day") for k in keys]
rec2 = [lv("T2", k, "discrete 2.5x noise", "rows_per_day") for k in keys]
fig, ax = plt.subplots(figsize=(8, 3.8))
ys = list(range(len(keys)))[::-1]
ax.barh([y + 0.18 for y in ys], base, height=0.34, color=RAW, label="store on any change")
ax.barh([y - 0.18 for y in ys], rec2, height=0.34, color=BLUE, label="recipe")
ax.set_yticks(ys, names2)
ax.set_xlabel("rows per day"); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{int(v / 1000)}k"))
tot_b = lv("R", "all six", "on any change", "rows_per_day"); tot_r = lv("R", "all six", "recipe", "rows_per_day")
ax.set_title(f"Recipe: {int(tot_b):,} rows a day down to {int(tot_r):,}", loc="left", color=INK, fontsize=12)
fig.legend(loc="lower center", ncol=2, frameon=False, fontsize=9.5, bbox_to_anchor=(0.5, 0.0))
fig.tight_layout(rect=(0, 0.07, 1, 1))
save(fig, "fig10-recipe.png")

# 6. Animation: the deadband band riding along the signal (every second is evaluated)
N = 240  # 4 minutes
seg = kettle[W0:W0 + N]
kept = [0]
for i in range(1, N):
    if abs(seg[i] - seg[kept[-1]]) >= 0.5:
        kept.append(i)
fig, ax = plt.subplots(figsize=(8, 3.6))
ax.set_xlim(0, N); ax.set_ylim(min(seg) - 0.8, max(seg) + 0.8)
ax.set_xlabel("seconds"); ax.set_ylabel("°F")
ax.set_title("0.5 °F deadband: a value is kept only when it leaves the band", loc="left", color=INK, fontsize=12)
raw_line, = ax.plot([], [], color=RAW, lw=1)
kept_dots, = ax.plot([], [], "o", color=BLUE, ms=6)
band = [ax.axhspan(0, 0, color=BLUE, alpha=0.12)]
counter = ax.text(0.99, 0.04, "", transform=ax.transAxes, ha="right", color=INK2)
fig.text(0.01, 0.01, "Generated from the replay kettle signal, not an Ignition screen.", fontsize=8.5, color=INK2, va="bottom")
fig.tight_layout(rect=(0, 0.05, 1, 1))


def frame(i):
    ks = [k for k in kept if k <= i]
    raw_line.set_data(range(i + 1), seg[:i + 1])
    kept_dots.set_data(ks, [seg[k] for k in ks])
    band[0].remove()
    band[0] = ax.axhspan(seg[ks[-1]] - 0.5, seg[ks[-1]] + 0.5, color=BLUE, alpha=0.12)
    counter.set_text(f"seen {i + 1}   kept {len(ks)}")
    return []


frame(N - 1)
check(fig, "anim-deadband.gif")
animation.FuncAnimation(fig, frame, frames=list(range(0, N, 2)) + [N - 1] * 24).save(
    os.path.join(OUT, "anim-deadband.gif"), writer=animation.PillowWriter(fps=12), dpi=90)
plt.close(fig)
print("figures written to", OUT)
