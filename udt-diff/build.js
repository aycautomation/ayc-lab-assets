// Puts the library and the example into one page: node build.js  -> udt-diff.html
'use strict';
const fs = require('fs');
const path = require('path');
const read = (f) => fs.readFileSync(path.join(__dirname, f), 'utf8');
const inScript = (s) => s.replace(/<\/(script)/gi, '<\\/$1').replace(/<!--/g, '<\\!--');

function build() {
  const sample = inScript(JSON.stringify({ a: read('examples/before.json'), b: read('examples/after.json') }));
  return read('src/page.html')
    .replace('/*LIB*/', () => '\n' + inScript(read('src/udtdiff.js')))
    .replace('/*SAMPLE*/null', () => sample);
}
if (require.main === module) fs.writeFileSync(path.join(__dirname, 'udt-diff.html'), build());
module.exports = build;
