#!/usr/bin/env python3
"""Replay one simulated day of 1-second process signals through two history deadband styles.

This models the storage rules described in the Ignition 8.3 docs ("Configuring Tag History"):
  discrete: store when |v - last stored| >= deadband; hold the last value between records
  analog:   sliding-window slope compression; linear interpolation between records
plus a forced store after max_s seconds without a record ("Max Time Between Samples").
It is a model of those rules, not Ignition itself. Experiment E002 repeats it on a real
Ignition trial gateway in the lab.

Noise is damped like a transmitter (TAU_S) and values are rounded to each tag's resolution (RES).
Standard library only. Deterministic (seeded). Usage:
  python3 replay.py > results.csv
"""
import csv
import math
import random
import sys

DAY = 86_400  # seconds of 1-s data


TAU_S = 3.0  # transmitter damping: noise is first-order filtered, so neighbouring seconds are related
RES = {"kettle_temp_F": 0.1, "tank_level_pct": 0.01, "flow_gpm": 0.1,
       "pressure_psi": 0.1, "motor_current_A": 0.1, "ph": 0.01}  # display/ADC resolution of each tag


def noise(rnd, sigma, n):
    """Correlated noise with standard deviation sigma: white noise through a first-order lag (TAU_S)."""
    a = math.exp(-1 / TAU_S)
    k = sigma * math.sqrt(1 - a * a)
    out, x = [], rnd.gauss(0, sigma)
    for _ in range(n):
        x = a * x + k * rnd.gauss(0, 1)
        out.append(x)
    return out


def quantize(vals, step):
    return [round(round(v / step) * step, 6) for v in vals]


def signals(seed=19):
    """Six signals, 1 value per second. Units in the name.

    Noise is Gaussian but damped (TAU_S) like a transmitter output, and each value is rounded
    to the tag's resolution (RES), so the data has the small steps real tags show.
    """
    rnd = random.Random(seed)
    T = range(DAY)
    raw = {}
    # Kettle temperature: holds 180 °F with slow heating cycles, noise sigma 0.2 °F
    n = noise(rnd, 0.2, DAY)
    raw["kettle_temp_F"] = [180 + 0.8 * math.sin(2 * math.pi * t / 1800) + n[t] for t in T]
    # Tank level: fills and drains over 4 h, noise sigma 0.05 %
    n = noise(rnd, 0.05, DAY)
    raw["tank_level_pct"] = [50 + 30 * math.sin(2 * math.pi * t / 14_400) + n[t] for t in T]
    # Flow: steps between 0 and 120 gpm every 20 min, noise sigma 1.5 gpm while running
    n = noise(rnd, 1.5, DAY)
    raw["flow_gpm"] = [max(0.0, 120 + n[t]) if (t // 1200) % 2 == 0 else 0.0 for t in T]
    # Line pressure: 65 psi with noise sigma 0.3 psi
    n = noise(rnd, 0.3, DAY)
    raw["pressure_psi"] = [65 + n[t] for t in T]
    # Motor current: 42 A with noise sigma 0.4 A, off for 2 h midday
    n = noise(rnd, 0.4, DAY)
    raw["motor_current_A"] = [0.0 if 43_200 <= t < 50_400 else 42 + n[t] for t in T]
    # Tank pH: 7.2 with slow drift, noise sigma 0.02
    n = noise(rnd, 0.02, DAY)
    raw["ph"] = [7.2 + 0.1 * math.sin(2 * math.pi * t / 43_200) + n[t] for t in T]
    return {k: quantize(v, RES[k]) for k, v in raw.items()}


EPS = 1e-9  # floating point: 65.3 - 65.0 comes out as 0.2999..., but it is a change of 0.3


def moved(v, ref, db):
    """True if v is at least one deadband from ref. A change of exactly one deadband counts, as it does in
    Ignition (E002, run 1); db=0 means any change."""
    return abs(v - ref) > EPS and abs(v - ref) >= db - EPS


def discrete(vals, db, max_s):
    rec = [(0, vals[0])]
    for t in range(1, len(vals)):
        lt, lv = rec[-1]
        if moved(vals[t], lv, db) or t - lt >= max_s:
            rec.append((t, vals[t]))
    return rec


def analog(vals, db, max_s):
    """Sliding-window compression: keep a corridor of slopes from the last stored point."""
    rec = [(0, vals[0])]
    hi, lo = math.inf, -math.inf
    prev = (0, vals[0])
    for t in range(1, len(vals)):
        t0, v0 = rec[-1]
        dt = t - t0
        up, dn = (vals[t] + db - v0) / dt, (vals[t] - db - v0) / dt
        nhi, nlo = min(hi, up), max(lo, dn)
        if nlo > nhi + EPS or dt >= max_s:  # a corridor that closes to exactly one line still fits
            # store the previous point (end of the corridor), restart from it
            rec.append(prev if prev[0] != t0 else (t, vals[t]))
            t0, v0 = rec[-1]
            dt = t - t0
            if dt > 0:
                hi, lo = (vals[t] + db - v0) / dt, (vals[t] - db - v0) / dt
            else:
                hi, lo = math.inf, -math.inf
        else:
            hi, lo = nhi, nlo
        prev = (t, vals[t])
    if rec[-1][0] != len(vals) - 1:
        rec.append((len(vals) - 1, vals[-1]))
    return rec


def rebuild(rec, n, style):
    out, j = [0.0] * n, 0
    for t in range(n):
        while j + 1 < len(rec) and rec[j + 1][0] <= t:
            j += 1
        t0, v0 = rec[j]
        if style == "analog" and j + 1 < len(rec):
            t1, v1 = rec[j + 1]
            out[t] = v0 + (v1 - v0) * (t - t0) / (t1 - t0)
        else:
            out[t] = v0
    return out


def avg10(vals):
    return [sum(vals[i:i + 10]) / 10 for i in range(0, len(vals) - 9, 10)]


def main():
    sig = signals()
    w = csv.writer(sys.stdout)
    w.writerow(["signal", "noise_sigma", "style", "deadband", "max_s", "stored_per_day",
                "kept_pct", "max_abs_err_1s", "rms_err_1s", "max_abs_err_10s_avg"])
    sigmas = {"kettle_temp_F": 0.2, "tank_level_pct": 0.05, "flow_gpm": 1.5,
              "pressure_psi": 0.3, "motor_current_A": 0.4, "ph": 0.02}
    # Deadbands as multiples of each signal's noise sigma: 0 (store every change), 1x, 2.5x, 5x
    for name, vals in sig.items():
        s = sigmas[name]
        ref10 = avg10(vals)
        for style in ("discrete", "analog"):
            for mult in (0, 1, 2.5, 5):
                db = round(s * mult, 4)
                max_s = 900
                if mult == 0:  # deadband 0 = store on any change of the (rounded) value
                    rec = discrete(vals, 0, max_s)
                else:
                    rec = (discrete if style == "discrete" else analog)(vals, db, max_s)
                rb = rebuild(rec, DAY, "discrete" if mult == 0 else style)
                errs = [abs(a - b) for a, b in zip(vals, rb)]
                e10 = [abs(a - b) for a, b in zip(ref10, avg10(rb))]
                w.writerow([name, s, style, db, max_s, len(rec), round(100 * len(rec) / DAY, 2),
                            round(max(errs), 3), round(math.sqrt(sum(e * e for e in errs) / DAY), 3),
                            round(max(e10), 3)])


if __name__ == "__main__":
    main()
