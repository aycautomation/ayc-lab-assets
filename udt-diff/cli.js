#!/usr/bin/env node
// Usage: node cli.js before.json after.json [--json | --md] [--ignore value,tooltip]
// Exit code: 0 = no changes, 1 = changes found, 2 = error. Handy in CI.
'use strict';
const fs = require('fs');
const U = require('./src/udtdiff.js');

function main(argv) {
  const files = [];
  let format = 'text';
  let ignore = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--json') format = 'json';
    else if (argv[i] === '--md') format = 'md';
    else if (argv[i] === '--ignore') ignore = (argv[++i] || '').split(',').filter(Boolean);
    else if (argv[i].startsWith('--')) throw new Error('Unknown option ' + argv[i]);
    else files.push(argv[i]);
  }
  if (files.length !== 2) throw new Error('Usage: node cli.js before.json after.json [--json | --md] [--ignore value,tooltip]');
  const [a, b] = files.map((f) => U.parse(fs.readFileSync(f, 'utf8'), f));
  const r = U.diff(a, b, { ignore });
  if (format === 'json') console.log(JSON.stringify(r, null, 2));
  else if (format === 'md') console.log(U.toMarkdown(r));
  else {
    r.warnings.forEach((w) => console.log('warning: ' + w));
    let last = null;
    for (const c of r.changes) {
      if (c.path !== last) console.log((last === null ? '' : '\n') + c.path);
      last = c.path;
      console.log('  ' + U.describe(c));
    }
    const hit = r.impacts.filter((i) => i.inherited.length);
    if (hit.length) console.log('\nInstances that pick up definition changes: ' + hit.map((i) => i.path).join(', '));
    const kept = r.impacts.filter((i) => i.shielded.length);
    if (kept.length) console.log('Instances that keep their own override of a changed setting: ' + kept.map((i) => i.path).join(', '));
    if (!r.changes.length) console.log('No changes.');
  }
  return r.changes.length ? 1 : 0;
}

try {
  process.exitCode = main(process.argv.slice(2));
} catch (e) {
  console.error(e.message);
  process.exitCode = 2;
}
