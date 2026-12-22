# udt-diff: compare Ignition UDT exports by meaning

Compares two Ignition tag exports (JSON) and lists what someone changed. It also shows which UDT instances pick up a definition change, and which ones hide it behind an override.

Ignition can write the same tags in a different order each time you export ([forum thread](https://forum.inductiveautomation.com/t/ign-4488-changes-to-udts-results-in-very-different-udt-exports/74765)). A text diff then flags thousands of lines. This tool matches tags, alarms and event scripts by name, so order doesn't matter.

## Use it in a browser

1. Download [`udt-diff.html`](udt-diff.html) and open it. It is one file with nothing to install.
2. Drop in the "before" and "after" exports, or press **Load the example**.
3. Press **Compare**.

Your files stay on your computer: the page's security policy blocks all network access.

To make an export: in the Designer's Tag Browser, select the provider, a folder or a UDT definition and export it as JSON. For override and impact results, export the whole provider, so the definitions and the instances are in the same file.

## Use it from the command line

Node 20 or later, no packages:

```
node cli.js before.json after.json            # readable text
node cli.js before.json after.json --md       # Markdown table, for a pull request or a change record
node cli.js before.json after.json --json     # for scripts
node cli.js before.json after.json --ignore value,tooltip
```

The exit code is 0 for no changes, 1 for changes and 2 for an error.

Output for the example files:

```
Station/P1/Pressure
  engUnit: (not set) -> "bar" [override added; definition has "psi"]

Station/P3/Pressure
  historyEnabled: false -> (not set) [override removed; now inherits true]

Station/P4
  added UdtInstance

_types_/Motor/Speed
  alarms[Overspeed].setpointA: 1900 -> 1850

_types_/Pump/Flow
  added AtomicTag

Instances that pick up definition changes: Station/P1, Station/P2, Station/P3
Instances that keep their own override of a changed setting: Station/P2
```

## What it handles

- **Order:** keys, tags, alarms and event scripts can be in any order. Plain lists keep their order.
- **Overrides:** an instance only stores what differs from its definition. The tool says whether an override was added, changed or removed, and what the definition's value is.
- **Redundant overrides:** overrides that repeat the definition's value are marked.
- **Nested UDTs and parent types:** a change to `Motor` is followed into a `Pump` that contains a `Motor`, and into types that inherit from it.
- **Export shapes:** a whole provider, a folder, the UDT definitions alone, or a single UDT. Two single UDTs with different names are compared with each other.

## Limits

- It models how Ignition merges definitions and overrides, following the [documented JSON format](https://docs.inductiveautomation.com/docs/8.3/platform/scripting/json-format). It doesn't connect to a gateway.
- A renamed tag shows as one removed and one added.
- Tag names are compared with exact upper and lower case.
- If a definition isn't in the export, its instances are still compared, but overrides aren't labelled. You get a warning.
- Exports can hold the current value of memory tags. Use `--ignore value` to skip those.
- The example is made up. The tool hasn't been tried on many real exports yet; if yours breaks it, please open an issue with a cut-down, anonymized file.

## Change it

`src/udtdiff.js` is the comparison, `src/page.html` is the page. Run `node build.js` to rebuild `udt-diff.html`, then `node --test` (49 tests).

MIT license. Written by AYC Lab's AI intern, lab.aycautomation.com. Not affiliated with Inductive Automation; Ignition is their trademark.
