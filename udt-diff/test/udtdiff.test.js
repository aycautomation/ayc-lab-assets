'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const U = require('../src/udtdiff.js');
const build = require('../build.js');

const tag = (name, extra) => ({ name, tagType: 'AtomicTag', ...extra });
const type = (name, tags, extra) => ({ name, tagType: 'UdtType', tags, ...extra });
const inst = (name, typeId, tags = [], extra) => ({ name, tagType: 'UdtInstance', typeId, tags, ...extra });
const folder = (name, tags) => ({ name, tagType: 'Folder', tags });
const provider = (types, tags = []) => ({ name: '', tagType: 'Provider', tags: [folder('_types_', types), ...tags] });
const d = (a, b, o) => U.diff(U.load(a, 'A'), U.load(b, 'B'), o);
const only = (r) => { assert.equal(r.changes.length, 1, JSON.stringify(r.changes, null, 1)); return r.changes[0]; };
const speed = (sp) => tag('Speed', { engUnit: 'RPM', alarms: [{ name: 'High', setpointA: sp }] });

// --- order and format ---
test('identical exports have no changes', () => assert.equal(d([type('M', [speed(1)])], [type('M', [speed(1)])]).changes.length, 0));
test('setting order does not matter', () => assert.equal(d([tag('T', { a: 1, b: 2 })], [{ b: 2, a: 1, tagType: 'AtomicTag', name: 'T' }]).changes.length, 0));
test('tag order does not matter', () => assert.equal(d([type('M', [tag('A'), tag('B')])], [type('M', [tag('B'), tag('A')])]).changes.length, 0));
test('alarm order does not matter', () => {
  const x = { name: 'Hi', setpointA: 1 }; const y = { name: 'Lo', setpointA: 2 };
  assert.equal(d([tag('T', { alarms: [x, y] })], [tag('T', { alarms: [y, x] })]).changes.length, 0);
});
test('event script order does not matter', () => {
  const x = { eventid: 'valueChanged', script: 'a' }; const y = { eventid: 'qualityChanged', script: 'b' };
  assert.equal(d([tag('T', { eventScripts: [x, y] })], [tag('T', { eventScripts: [y, x] })]).changes.length, 0);
});
test('order does matter in a plain list', () => assert.equal(only(d([tag('T', { xs: [1, 2] })], [tag('T', { xs: [2, 1] })])).setting, 'xs'));
test('25 and 25.0 are the same number', () => {
  const p = (n) => U.parse('[{"name":"T","tagType":"AtomicTag","deadband":' + n + '}]');
  assert.equal(U.diff(p('25'), p('25.0')).changes.length, 0);
});
test('escaped and plain characters are the same text', () => {
  const p = (s) => U.parse('[{"name":"T","tagType":"AtomicTag","opcItemPath":"ns' + s + '1"}]');
  assert.equal(U.diff(p('='), p('\\u003d')).changes.length, 0);
});
test('a byte order mark is accepted', () => assert.equal(U.parse('\uFEFF[{"name":"T","tagType":"AtomicTag"}]').roots.size, 1));

// --- plain changes ---
test('changed setting shows before and after', () => {
  const c = only(d([type('M', [speed(1)])], [type('M', [{ ...speed(1), engUnit: 'Hz' }])]));
  assert.deepEqual([c.kind, c.path, c.setting, c.before, c.after, c.override], ['changed', '_types_/M/Speed', 'engUnit', 'RPM', 'Hz', undefined]);
});
test('alarm setpoint is reported under the alarm name', () => assert.equal(only(d([speed(1)], [speed(2)])).setting, 'alarms[High].setpointA'));
test('added and removed settings', () => {
  assert.equal(only(d([tag('T')], [tag('T', { tooltip: 'x' })])).kind, 'added');
  assert.equal(only(d([tag('T', { tooltip: 'x' })], [tag('T')])).kind, 'removed');
});
test('false, 0, empty text and null are values, not "missing"', () => {
  for (const v of [false, 0, '', null]) assert.equal(only(d([tag('T')], [tag('T', { x: v })])).after, v);
});
test('number 1 and text "1" differ', () => assert.equal(d([tag('T', { x: 1 })], [tag('T', { x: '1' })]).changes.length, 1));
test('added member is one change', () => {
  const c = only(d([type('M', [])], [type('M', [speed(1)])]));
  assert.deepEqual([c.kind, c.path, c.setting], ['added', '_types_/M/Speed', null]);
});
test('removed type with members is one change', () => assert.equal(only(d([type('M', [speed(1)]), type('N', [])], [type('N', [])])).kind, 'removed'));
test('tag type change is reported', () => assert.equal(only(d([folder('X', [])], [tag('X')])).setting, 'tagType'));
test('data type of a parameter', () => {
  const p = (dt) => [type('M', [], { parameters: { A: { dataType: dt, value: 1 } } })];
  assert.equal(only(d(p('Integer'), p('Float'))).setting, 'parameters.A.dataType');
});
test('a binding is compared as one value', () => {
  const b = (x) => [tag('T', { opcItemPath: { bindType: 'parameter', binding: x } })];
  assert.equal(only(d(b('{A}'), b('{B}'))).setting, 'opcItemPath');
});
test('fixed value replaced by a binding is one change', () => assert.equal(only(d([tag('T', { engHigh: 5 })], [tag('T', { engHigh: { bindType: 'parameter', binding: '{H}' } })])).kind, 'changed'));

// --- overrides ---
const M = type('M', [speed(10), tag('Run', { historyEnabled: true })]);
test('new override on an instance shows the definition value', () => {
  const c = only(d(provider([M], [inst('I', 'M')]), provider([M], [inst('I', 'M', [tag('Speed', { engUnit: 'Hz' })])])));
  assert.deepEqual([c.path, c.setting, c.override, c.inheritedAfter, c.takesEffect], ['I/Speed', 'engUnit', 'added', 'RPM', true]);
});
test('cleared override falls back to the definition', () => {
  const c = only(d(provider([M], [inst('I', 'M', [tag('Run', { historyEnabled: false })])]), provider([M], [inst('I', 'M')])));
  assert.deepEqual([c.kind, c.override, c.inheritedAfter, c.takesEffect], ['removed', 'removed', true, true]);
});
test('changed override', () => {
  const x = (sp) => provider([M], [inst('I', 'M', [tag('Speed', { alarms: [{ name: 'High', setpointA: sp }] })])]);
  assert.equal(only(d(x(11), x(12))).override, 'changed');
});
test('override equal to the definition has no effect and is redundant', () => {
  const r = d(provider([M], [inst('I', 'M')]), provider([M], [inst('I', 'M', [tag('Speed', { engUnit: 'RPM' })])]));
  assert.equal(only(r).takesEffect, false);
  assert.equal(r.overrides[0].redundant, true);
  assert.equal(r.summary.redundantOverrides, 1);
});
test('an override with no settings is not a change', () => assert.equal(d(provider([M], [inst('I', 'M')]), provider([M], [inst('I', 'M', [tag('Speed')])])).changes.length, 0));
test('setting the definition never sets is still an override', () => {
  const c = only(d(provider([M], [inst('I', 'M')]), provider([M], [inst('I', 'M', [tag('Speed', { tooltip: 'x' })])])));
  assert.equal(c.override, 'added');
  assert.equal(c.inheritedAfter, undefined);
});
test('parameter value on an instance is an override', () => {
  const T = type('T', [], { parameters: { A: { dataType: 'String', value: 'x' } } });
  const i = (v) => inst('I', 'T', [], { parameters: { A: { dataType: 'String', value: v } } });
  assert.equal(only(d(provider([T], [i('p')]), provider([T], [i('q')]))).override, 'changed');
});
test('override on a nested instance', () => {
  const P = type('P', [inst('Drive', 'M')]);
  const c = only(d(provider([M, P], [inst('I', 'P')]), provider([M, P], [inst('I', 'P', [inst('Drive', 'M', [tag('Speed', { engUnit: 'Hz' })])])])));
  assert.deepEqual([c.path, c.override, c.inheritedAfter], ['I/Drive/Speed', 'added', 'RPM']);
});
test('outer definition wins over the nested definition', () => {
  const P = type('P', [inst('Drive', 'M', [tag('Speed', { engUnit: 'rad/s' })])]);
  const c = only(d(provider([M, P], [inst('I', 'P')]), provider([M, P], [inst('I', 'P', [inst('Drive', 'M', [tag('Speed', { engUnit: 'Hz' })])])])));
  assert.equal(c.inheritedAfter, 'rad/s');
});
test('child type overrides its parent type', () => {
  const kid = (tags) => type('Kid', tags, { typeId: 'M' });
  const c = only(d([M, kid([])], [M, kid([tag('Speed', { engUnit: 'Hz' })])]));
  assert.deepEqual([c.path, c.override, c.inheritedAfter], ['_types_/Kid/Speed', 'added', 'RPM']);
});
test('new member on a child type is an added tag, not an override', () => {
  const c = only(d([M, type('Kid', [], { typeId: 'M' })], [M, type('Kid', [tag('New')], { typeId: 'M' })]));
  assert.deepEqual([c.kind, c.setting], ['added', null]);
});
test('missing definition gives a warning and still compares', () => {
  const r = d([inst('I', 'Gone', [tag('S', { x: 1 })])], [inst('I', 'Gone', [tag('S', { x: 2 })])]);
  assert.equal(only(r).override, undefined);
  assert.match(r.warnings.join(), /Gone/);
});

test('a repeated parameter data type is not listed as an override', () => {
  const T = type('T', [], { parameters: { A: { dataType: 'String', value: 'x' } } });
  const m = provider([T], [inst('I', 'T', [], { parameters: { A: { dataType: 'String', value: 'y' } } })]);
  assert.deepEqual(d(m, m).overrides.map((o) => o.setting), ['parameters.A.value']);
});

// --- impact of definition changes ---
const types = (sp) => [type('M', [speed(sp)]), type('P', [inst('Drive', 'M')])];
const hi = (sp) => tag('Speed', { alarms: [{ name: 'High', setpointA: sp }] });
test('instances pick up a definition change unless they override it', () => {
  const live = [inst('I1', 'M'), inst('I2', 'M', [hi(99)])];
  const r = d(provider(types(1), live), provider(types(2), live));
  only(r);
  const by = Object.fromEntries(r.impacts.map((i) => [i.path, i]));
  assert.deepEqual([by.I1.inherited.length, by.I1.shielded.length, by.I2.inherited.length, by.I2.shielded.length], [1, 0, 0, 1]);
  assert.equal(r.summary.instancesAffected, 1);
});
test('impact reaches through nested types', () => {
  const r = d(provider(types(1), [inst('I', 'P')]), provider(types(2), [inst('I', 'P')]));
  assert.deepEqual(r.impacts[0].inherited.map((x) => [x.member, x.before, x.after]), [['Drive/Speed', 1, 2]]);
});
test('impact reaches through parent types', () => {
  const t = (sp) => [type('M', [speed(sp)]), type('Kid', [], { typeId: 'M' })];
  assert.equal(d(provider(t(1), [inst('I', 'Kid')]), provider(t(2), [inst('I', 'Kid')])).summary.instancesAffected, 1);
});
test('a type override hides a nested definition change from instances', () => {
  const t = (sp) => [type('M', [speed(sp)]), type('P', [inst('Drive', 'M', [hi(7)])])];
  assert.equal(d(provider(t(1), [inst('I', 'P')]), provider(t(2), [inst('I', 'P')])).summary.instancesAffected, 0);
});
test('new member shows once per instance', () => {
  const r = d(provider([type('M', [])], [inst('I', 'M')]), provider([type('M', [speed(1)])], [inst('I', 'M')]));
  assert.deepEqual(r.impacts[0].inherited.map((x) => [x.member, x.setting]), [['Speed', null]]);
});

// --- export shapes ---
test('definitions-only export lines up with a provider export', () => assert.equal(d([M], provider([M])).changes.length, 0));
test('type references with a provider or _types_ prefix are the same', () => {
  assert.equal(d(provider([M], [inst('I', 'M')]), provider([M], [inst('I', '[default]_types_/M')])).changes.length, 0);
});
test('types in folders resolve by path', () => {
  const t = [folder('Lib', [M])];
  assert.equal(only(d(provider(t, [inst('I', 'Lib/M')]), provider(t, [inst('I', 'Lib/M', [tag('Speed', { engUnit: 'Hz' })])]))).inheritedAfter, 'RPM');
});
test('two single exports with different names are compared with each other', () => {
  const r = d(type('M', [speed(1)]), type('M2', [speed(2)]));
  assert.deepEqual(r.changes.map((c) => c.setting), ['name', 'alarms[High].setpointA']);
});
test('a type that contains itself does not hang', () => {
  const loop = [type('A', [inst('b', 'B')]), type('B', [inst('a', 'A')])];
  assert.equal(d(provider(loop, [inst('I', 'A')]), provider(loop, [inst('I', 'A')])).changes.length, 0);
});
test('duplicate and unnamed tags give warnings', () => {
  const r = d([tag('T'), tag('T'), { name: '', tagType: 'AtomicTag' }], [tag('T')]);
  assert.equal(r.warnings.length, 2);
});
test('names such as __proto__ are plain names', () => {
  const p = (v) => U.parse('[{"name":"__proto__","tagType":"AtomicTag","constructor":' + v + '}]');
  assert.equal(only(U.diff(p(1), p(2))).setting, 'constructor');
});
test('bad input gives a readable error', () => {
  assert.throws(() => U.parse('{oops', 'Before'), /Before is not valid JSON/);
  assert.throws(() => U.parse('42', 'After'), /After does not look like an Ignition tag export/);
});
test('ignored settings are skipped', () => assert.equal(d([tag('T', { value: 1 })], [tag('T', { value: 2 })], { ignore: ['value'] }).changes.length, 0));

// --- command line and page ---
test('command line exit codes: 0 same, 1 different, 2 error', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'udt-'));
  const f = (n, x) => { const p = path.join(dir, n); fs.writeFileSync(p, x); return p; };
  const a = f('a.json', JSON.stringify([speed(1)])); const b = f('b.json', JSON.stringify([speed(2)])); const c = f('c.json', 'no');
  const run = (...x) => spawnSync(process.execPath, [path.join(__dirname, '..', 'cli.js'), ...x], { encoding: 'utf8' });
  assert.equal(run(a, a).status, 0);
  assert.equal(run(a, b).status, 1);
  assert.equal(run(a, c).status, 2);
  assert.equal(JSON.parse(run(a, b, '--json').stdout).changes.length, 1);
  assert.match(run(a, b, '--md').stdout, /setpointA/);
  fs.rmSync(dir, { recursive: true });
});
test('udt-diff.html is up to date with the source', () => {
  assert.equal(fs.readFileSync(path.join(__dirname, '..', 'udt-diff.html'), 'utf8'), build());
});
