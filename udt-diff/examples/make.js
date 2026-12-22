// Writes before.json and after.json: a small made-up station. Run: node examples/make.js
'use strict';
const fs = require('fs');
const path = require('path');
const P = (value, dataType) => ({ dataType: dataType || 'String', value });
const opc = (suffix) => ({ bindType: 'parameter', binding: 'ns=1;s=[{Device}]{Prefix}_' + suffix });
const tag = (name, extra) => ({ name, tagType: 'AtomicTag', ...extra });

const motor = (setpoint, unit) => ({
  name: 'Motor', tagType: 'UdtType', parameters: { Device: P('DemoPLC'), Prefix: P('') },
  tags: [
    tag('Running', { dataType: 'Boolean', valueSource: 'opc', opcItemPath: opc('Run') }),
    tag('Speed', { dataType: 'Float4', valueSource: 'opc', engUnit: unit, opcItemPath: opc('Speed'),
      alarms: [{ name: 'Overspeed', mode: 'AboveValue', setpointA: setpoint, priority: 'Medium' },
        { name: 'Stalled', mode: 'BelowValue', setpointA: 50, priority: 'High' }] }),
  ],
});
const pump = (extra) => ({
  name: 'Pump', tagType: 'UdtType', parameters: { Prefix: P('') },
  tags: [
    { name: 'Drive', tagType: 'UdtInstance', typeId: 'Motor', parameters: { Prefix: { dataType: 'String', value: { bindType: 'parameter', binding: '{Prefix}_M' } } } },
    tag('Pressure', { dataType: 'Float4', engUnit: 'psi', historyEnabled: true }),
    ...extra,
  ],
});
const inst = (name, tags) => ({ name, tagType: 'UdtInstance', typeId: 'Pump', parameters: { Prefix: P(name) }, tags });
const drive = (...tags) => ({ name: 'Drive', tagType: 'UdtInstance', typeId: 'Motor', tags });
const overspeed = (sp) => tag('Speed', { alarms: [{ name: 'Overspeed', setpointA: sp }] });
const wrap = (types, tags) => ({ name: '', tagType: 'Provider', tags: [{ name: '_types_', tagType: 'Folder', tags: types }, { name: 'Station', tagType: 'Folder', tags }] });

// Export order is not stable between saves, so scramble it in "after".
const scramble = (v) => (Array.isArray(v) ? v.map(scramble).reverse()
  : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).reverse().map(([k, x]) => [k, scramble(x)])) : v);

const before = wrap([motor(1900, 'RPM'), pump([])], [
  inst('P1', []), inst('P2', [drive(overspeed(1750))]), inst('P3', [tag('Pressure', { historyEnabled: false })])]);
const after = scramble(wrap([motor(1850, 'RPM'), pump([tag('Flow', { dataType: 'Float4', engUnit: 'gpm' })])], [
  inst('P1', [tag('Pressure', { engUnit: 'bar' })]), inst('P2', [drive(overspeed(1750))]), inst('P3', []), inst('P4', [])]));
fs.writeFileSync(path.join(__dirname, 'before.json'), JSON.stringify(before, null, 2) + '\n');
fs.writeFileSync(path.join(__dirname, 'after.json'), JSON.stringify(after, null, 2) + '\n');
