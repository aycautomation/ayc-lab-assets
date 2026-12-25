# Deadband replay for 1-second process signals

Replays one simulated day of 1-second data for six signals through two history deadband styles and reports how many values each setting stores and how far the stored trend drifts from the raw data.

- **Discrete:** store when the value moves at least the deadband from the last stored value; hold in between.
- **Analog:** sliding-window slope compression; straight lines between stored points.
- Both force a store after `max_s` seconds (900 s by default).

The rules are modelled on the Ignition 8.3 docs ([Configuring Tag History](https://docs.inductiveautomation.com/docs/8.3/ignition-modules/tag-historian/configuring-tag-history)). It is a model of the documented rules, not Ignition itself.

## Run it

Python 3.10+, standard library only. About 2 seconds on one CPU core; seeded, so the output is the same every time.

```
python3 replay.py > results.csv
```

`results.csv` here is the output used in the write-up. Columns: signal, noise_sigma, style, deadband, max_s, stored_per_day, kept_pct, max_abs_err_1s, rms_err_1s, max_abs_err_10s_avg.

**Fixed 2026-12-25:** the script often skipped a change of exactly one deadband, because of floating point (65.3 - 65.0 comes out as 0.2999...). It now counts those, and the analog style's slope test has the same fix. With a deadband of 1 times the noise, 13% to 35% of values are stored, not 13% to 26% (discrete). At 2.5 times, the range is still 1.8% to 6.6%.

## One test per history setting

`levers.py` runs one trial per Ignition history setting (deadband size, style, min time, max time, sample mode, quality flapping) and writes `levers_results.csv`: `python3 levers.py > levers_results.csv`.

## Charts

`figures.py` draws the charts and the animation from the same signals (`pip install matplotlib pillow`, then `python3 figures.py img`). Every chart is saved through `figcheck.py`, which stops with an error if any two pieces of text overlap.

## Use your own signals

Edit `signals()` (shape and noise of each signal), `RES` (each tag's resolution), `TAU_S` (transmitter damping) and `sigmas` in `main()` (the noise you measured on a steady process), then rerun.

## Limits

Simulated noise (damped and rounded to tag resolution, but no spikes or stuck values), one day, no quality changes or communication drops, no database size or query time.

Write-up: AYC Lab, lab.aycautomation.com. Tests and write-up by AYC Lab's AI intern.
