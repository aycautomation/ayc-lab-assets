#!/usr/bin/env python3
"""One trial per Ignition tag history lever, on replay.py's six 1-second signals.

Trials (designed from the Ignition 8.3 docs and the Ignition forum threads listed in README.md):
  T1 baseline       store on any change
  T2 deadband       discrete historical deadband at 1x, 2.5x, 5x each signal's noise
  T3 style          discrete vs analog: rows, worst error, how far the newest row lags the live value
  T4 ramp           a steady 1-hour ramp (the forum's suggested analog test)
  T5 min time       Min Time Between Samples 0/15/60 s on top of the 2.5x deadband
  T6 max time       Max Time Between Samples 60/300/900/3600 s on a steady line pressure
  T7 sample mode    On Change vs Periodic (5 s, 15 s): rows and how late a pump start shows up
  T8 quality        a tag whose quality flips every 5 s
  R  recipe         the combination I'd start with, summed over the six signals

Output: CSV rows trial,signal,setting,metric,value. Deterministic. Standard library only.
  python3 levers.py > levers_results.csv
It models the documented rules; it is not Ignition. E002 repeats these on a trial gateway.
"""
import csv
import sys

import replay

SIGMA = {"kettle_temp_F": 0.2, "tank_level_pct": 0.05, "flow_gpm": 1.5,
         "pressure_psi": 0.3, "motor_current_A": 0.4, "ph": 0.02}
DAY = replay.DAY


def discrete_full(vals, db, min_s=0, max_s=900, every=1):
    """Discrete deadband with min/max time and a sample interval (every=1: On Change at 1 s tag group;
    every=N: Periodic, history looks every N seconds). Min time follows IA support's forum description:
    the deadband window moves as soon as an out-of-band value is seen; once min time has passed the value
    that last moved the window is logged with its own timestamp."""
    rec = [(0, vals[0])]
    ref, pending = vals[0], None
    for t in range(every, len(vals), every):
        v = vals[t]
        if abs(v - ref) >= db and abs(v - ref) > 1e-9:
            ref, pending = v, (t, v)
        last = rec[-1][0]
        if pending and t - last >= min_s:
            rec.append(pending); pending = None
        elif not pending and t - last >= max_s:
            rec.append((t, v)); ref = v
    return rec


def worst_error(vals, rec, style):
    rb = replay.rebuild(rec, len(vals), style)
    return max(abs(a - b) for a, b in zip(vals, rb))


def avg10_error(vals, rec, style):
    rb = replay.rebuild(rec, len(vals), style)
    return max(abs(a - b) for a, b in zip(replay.avg10(vals), replay.avg10(rb)))


def newest_row_lag(vals, rec, lag):
    """Largest gap between the live value and the newest row already written.
    lag = samples before a row can be written: 0 discrete, 1 analog (it waits for the next point)."""
    worst, j = 0.0, 0
    for t in range(len(vals)):
        while j + 1 < len(rec) and rec[j + 1][0] + lag <= t:
            j += 1
        worst = max(worst, abs(vals[t] - rec[j][1]))
    return worst


def main():
    sig = replay.signals()
    w = csv.writer(sys.stdout)
    w.writerow(["trial", "signal", "setting", "metric", "value"])
    row = lambda *a: w.writerow([*a[:4], round(a[4], 3) if isinstance(a[4], float) else a[4]])

    for name, vals in sig.items():
        s = SIGMA[name]
        base = discrete_full(vals, 1e-9)
        row("T1", name, "on any change", "rows_per_day", len(base))
        for mult in (1, 2.5, 5):
            rec = discrete_full(vals, s * mult)
            row("T2", name, f"discrete {mult}x noise", "rows_per_day", len(rec))
            row("T2", name, f"discrete {mult}x noise", "max_err_10s_avg", avg10_error(vals, rec, "discrete"))
        db = s * 2.5
        for style in ("discrete", "analog"):
            rec = discrete_full(vals, db) if style == "discrete" else replay.analog(vals, db, 900)
            row("T3", name, f"{style} 2.5x", "rows_per_day", len(rec))
            row("T3", name, f"{style} 2.5x", "worst_err_over_deadband", worst_error(vals, rec, style) / db)
            row("T3", name, f"{style} 2.5x", "newest_row_lag_over_deadband",
                newest_row_lag(vals, rec, 0 if style == "discrete" else 1) / db)
        for min_s in (0, 15, 60):
            rec = discrete_full(vals, db, min_s=min_s)
            gaps = [b[0] - a[0] for a, b in zip(rec, rec[1:])]
            row("T5", name, f"discrete 2.5x, min {min_s} s", "rows_per_day", len(rec))
            row("T5", name, f"discrete 2.5x, min {min_s} s", "shortest_gap_s", min(gaps))
            row("T5", name, f"discrete 2.5x, min {min_s} s", "max_err_10s_avg", avg10_error(vals, rec, "discrete"))
        for every in (1, 5, 15):
            rec = discrete_full(vals, db, every=every)
            lab = f"{'on change' if every == 1 else f'periodic {every} s'}, discrete 2.5x"
            row("T7", name, lab, "rows_per_day", len(rec))
            row("T7", name, lab, "max_err_10s_avg", avg10_error(vals, rec, "discrete"))

    # T4 ramp
    ramp = [round(0.01 * t, 2) for t in range(3600)]
    for style in ("discrete", "analog"):
        rec = discrete_full(ramp, 0.5) if style == "discrete" else replay.analog(ramp, 0.5, 900)
        row("T4", "ramp", f"{style} 0.5", "rows_per_hour", len(rec))
        row("T4", "ramp", f"{style} 0.5", "newest_row_lag", newest_row_lag(ramp, rec, 0 if style == "discrete" else 1))

    # T6 max time on a steady line pressure with a deadband wider than its noise ever reaches
    p = sig["pressure_psi"]
    for max_s in (60, 300, 900, 3600):
        rec = discrete_full(p, 2.0, max_s=max_s)
        row("T6", "pressure_psi", f"discrete 2.0 psi, max {max_s} s", "rows_per_day", len(rec))

    # T7 delay: how late a pump start (0 -> 120 gpm) appears in history
    f = [0.0] * 7 + sig["flow_gpm"][:-7]  # shift 7 s so pump starts don't line up with the sample clock
    starts = list(range(2407, DAY, 2400))
    for every in (1, 5, 15):
        rec = discrete_full(f, 3.75, every=every)
        d = []
        for t0 in starts:
            d.append(next(t for t, v in rec if t >= t0 and v > 60) - t0)
        row("T7", "flow_gpm", f"{'on change' if every == 1 else f'periodic {every} s'}", "worst_start_delay_s", max(d))

    # T8 quality flapping: every quality change is stored, whatever the deadband
    row("T8", "any", "quality flips every 5 s", "rows_per_day", len(range(0, DAY, 5)))

    # R recipe: discrete 2.5x noise, min 0, max 900 s, on change; vs store on any change; summed over six signals
    tot_base = sum(len(discrete_full(v, 1e-9)) for v in sig.values())
    tot_rec = sum(len(discrete_full(v, SIGMA[n] * 2.5)) for n, v in sig.items())
    row("R", "all six", "on any change", "rows_per_day", tot_base)
    row("R", "all six", "recipe", "rows_per_day", tot_rec)
    row("R", "all six", "recipe", "cut_pct", 100 * (1 - tot_rec / tot_base))


if __name__ == "__main__":
    main()
