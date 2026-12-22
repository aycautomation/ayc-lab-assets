/*
 * udt-diff: compare two Ignition tag/UDT JSON exports by meaning, not by text.
 * No dependencies. Works in a browser (window.UdtDiff) and in Node (require).
 *
 * How it works: each export becomes a tree of tags matched by name. A tag's settings
 * are flattened to "keys" such as  alarms[High].setpointA  or  parameters.Area.value .
 * Order never matters for keys, tags, alarms or event scripts.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.UdtDiff = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Settings that identify a tag. They are handled by the tree walk, not as plain settings.
  const STRUCTURE = new Set(['name', 'tags', 'tagType']);
  // Fields that identify an item in a list, by priority. Alarms use name, event scripts use eventid.
  const ID_FIELDS = ['name', 'eventid', 'eventId', 'id'];
  const SEP = '\u0000';

  const byPath = (x, y) => (x.path < y.path ? -1 : x.path > y.path ? 1 : 0);
  const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

  function canonical(v) {
    if (Array.isArray(v)) return '[' + v.map(canonical).join(',') + ']';
    if (isObj(v)) return '{' + Object.keys(v).sort().map((k) => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}';
    return JSON.stringify(v);
  }
  const same = (a, b) => (a === undefined || b === undefined ? a === b : canonical(a) === canonical(b));

  // "[default]_types_/Pumps/Motor", "_types_/Pumps/Motor" and "Pumps/Motor" are the same type.
  function cleanTypeId(id) {
    return String(id).replace(/^\[[^\]]*\]/, '').replace(/^\/?_types_\//, '').replace(/^\//, '');
  }

  function listId(items) {
    if (!items.length || !items.every(isObj)) return null;
    for (const f of ID_FIELDS) {
      const ids = items.map((i) => i[f]);
      if (ids.every((x) => typeof x === 'string' && x !== '') && new Set(ids).size === ids.length) return f;
    }
    return null;
  }

  // Flatten one setting into Map(key -> value). A binding is compared as one value.
  function flattenValue(key, v, out) {
    if (isObj(v) && !('bindType' in v) && Object.keys(v).length) {
      for (const k of Object.keys(v)) flattenValue(key + '.' + k, v[k], out);
      return;
    }
    if (Array.isArray(v)) {
      const f = listId(v);
      if (f) {
        for (const item of v) {
          const base = key + '[' + item[f] + ']';
          const rest = Object.keys(item).filter((k) => k !== f);
          if (!rest.length) out.set(base, {});
          for (const k of rest) flattenValue(base + '.' + k, item[k], out);
        }
        return;
      }
    }
    out.set(key, v);
  }

  function parse(text, label) {
    let data;
    try {
      data = JSON.parse(String(text).replace(/^\uFEFF/, ''));
    } catch (e) {
      throw new Error((label || 'File') + ' is not valid JSON: ' + e.message);
    }
    return load(data, label);
  }

  function load(data, label) {
    label = label || 'File';
    let roots;
    if (Array.isArray(data)) roots = data;
    else if (isObj(data) && (data.tagType === 'Provider' || (!data.name && Array.isArray(data.tags)))) roots = data.tags || [];
    else if (isObj(data) && data.name) roots = [data];
    if (!roots || !roots.every(isObj)) {
      throw new Error(label + ' does not look like an Ignition tag export (expected tags with a "name").');
    }
    const warnings = [];
    const model = { roots: new Map(), types: new Map(), warnings, label, cache: new Map() };

    const build = (raw, path) => {
      const node = { name: raw.name, tagType: raw.tagType || '', path, props: new Map(), children: new Map() };
      if (raw.typeId) node.typeId = cleanTypeId(raw.typeId);
      for (const k of Object.keys(raw)) {
        if (STRUCTURE.has(k)) continue;
        if (k === 'typeId') { if (raw.typeId) node.props.set('typeId', node.typeId); continue; }
        flattenValue(k, raw[k], node.props);
      }
      addAll(raw.tags || [], node.children, path);
      return node;
    };
    const addAll = (list, into, parentPath) => {
      for (const raw of list) {
        if (!isObj(raw) || typeof raw.name !== 'string' || raw.name === '') {
          warnings.push(label + ': skipped a tag with no name under "' + (parentPath || 'the top level') + '".');
          continue;
        }
        const path = parentPath ? parentPath + '/' + raw.name : raw.name;
        if (into.has(raw.name)) {
          warnings.push(label + ': "' + path + '" appears twice; only the first one is compared.');
          continue;
        }
        into.set(raw.name, build(raw, path));
      }
    };

    // Exports of the UDT Definitions tab have no _types_ folder. Put those definitions under one,
    // so they line up with a whole-provider export.
    const holdsTypes = (t) => t.tagType === 'UdtType' ||
      (t.tagType === 'Folder' && t.name !== '_types_' && (t.tags || []).some((c) => isObj(c) && holdsTypes(c)));
    const typesFolder = roots.find((r) => r.name === '_types_');
    const loose = roots.filter((r) => r !== typesFolder && holdsTypes(r));
    const rest = roots.filter((r) => r !== typesFolder && !loose.includes(r));
    const typeTags = ((typesFolder && typesFolder.tags) || []).concat(loose);
    const all = rest.slice();
    if (typesFolder || loose.length) all.unshift({ name: '_types_', tagType: 'Folder', tags: typeTags });
    addAll(all, model.roots, '');

    const index = (node) => {
      if (node.tagType === 'UdtType') { model.types.set(node.path.replace(/^_types_\//, ''), node); return; }
      node.children.forEach(index);
    };
    if (model.roots.has('_types_')) index(model.roots.get('_types_'));
    return model;
  }

  // Exact path first. If a folder of definitions was exported on its own, its parent folders are
  // missing from the paths, so fall back to a match on the end of the path, only if it is unique.
  function findType(model, typeId) {
    if (!typeId) return null;
    if (model.types.has(typeId)) return model.types.get(typeId);
    const hits = [...model.types.keys()].filter((p) => typeId.endsWith('/' + p));
    return hits.length === 1 ? model.types.get(hits[0]) : null;
  }

  const key = (rel, prop) => rel + SEP + prop;
  const under = (rel, k) => {
    const i = k.indexOf(SEP);
    const p = k.slice(0, i);
    return key(rel && p ? rel + '/' + p : rel || p, k.slice(i + 1));
  };
  const isEmpty = (v) => (Array.isArray(v) && !v.length) || (isObj(v) && !Object.keys(v).length);

  // What a definition hands down: every member and setting, after its own parents are applied.
  function inheritedFrom(model, node, stack) {
    const type = findType(model, node.typeId);
    if (!type || stack.includes(type.path)) return new Map();
    const eff = effective(model, type, stack);
    const out = new Map(eff);
    for (const k of ['tagType', 'typeId']) out.delete(key('', k));
    return out;
  }

  // Map("member/path" + SEP + "setting" -> value) that the tag really runs with.
  function effective(model, node, stack) {
    stack = stack || [];
    if (node.tagType === 'UdtType' && model.cache.has(node)) return model.cache.get(node);
    const next = node.tagType === 'UdtType' ? stack.concat(node.path) : stack;
    const out = inheritedFrom(model, node, next);
    overlay(model, node, '', out, next);
    if (node.tagType === 'UdtType' && !stack.length) model.cache.set(node, out);
    return out;
  }

  function overlay(model, node, rel, out, stack) {
    if (node.tagType) out.set(key(rel, 'tagType'), node.tagType);
    node.props.forEach((v, k) => {
      // An empty list or object in an override adds nothing: Ignition merges it with the definition.
      if (isEmpty(v) && [...out.keys()].some((x) => x.startsWith(key(rel, k)))) return;
      out.set(key(rel, k), v);
    });
    node.children.forEach((child) => {
      const crel = rel ? rel + '/' + child.name : child.name;
      if (child.typeId) {
        inheritedFrom(model, child, stack).forEach((v, k) => {
          const kk = under(crel, k);
          if (!out.has(kk)) out.set(kk, v);
        });
      }
      overlay(model, child, crel, out, stack);
    });
  }

  const inherits = (node) => !!node && !!node.typeId;

  /*
   * diff(a, b, options) -> { changes, impacts, overrides, warnings, summary }
   *   changes:   what someone edited. One entry per setting, or one per added/removed tag.
   *   impacts:   instances that behave differently, or are protected by an override, because a
   *              definition changed.
   *   overrides: every override in B, with the inherited value and whether it is redundant.
   * options.ignore: setting names to skip, for example ['value'].
   */
  function diff(a, b, options) {
    const ignore = new Set((options && options.ignore) || []);
    const skip = (prop) => ignore.has(prop) || ignore.has(prop.split(/[.[]/)[0]) || ignore.has(prop.split('.').pop());
    const changes = [];
    const warnings = a.warnings.concat(b.warnings);
    const missing = new Set();

    // ctx: the nearest tag above (or at) this one that inherits from a definition, on each side.
    const ctxFor = (model, node, parent) => {
      if (inherits(node)) {
        if (!findType(model, node.typeId)) { missing.add(node.typeId); if (!parent) return null; }
        const own = inheritedFrom(model, node, node.tagType === 'UdtType' ? [node.path] : []);
        if (!parent) return { base: own, rel: '', known: true };
        // Nested instance: what the outer definition says wins over what the nested type says.
        const rel = parent.rel ? parent.rel + '/' + node.name : node.name;
        const base = new Map(parent.base);
        own.forEach((v, k) => { const kk = under(rel, k); if (!base.has(kk)) base.set(kk, v); });
        return { base, rel };
      }
      return parent ? { base: parent.base, rel: parent.rel ? parent.rel + '/' + node.name : node.name } : null;
    };
    const has = (ctx, name) => !!ctx && ctx.base.has(key(ctx.rel ? ctx.rel + '/' + name : name, 'tagType'));

    const compareProps = (na, nb, ca, cb, path) => {
      const names = new Set([...na.props.keys(), ...nb.props.keys()]);
      if (na.tagType && nb.tagType && na.tagType !== nb.tagType) {
        changes.push({ kind: 'changed', path, target: nb.tagType, setting: 'tagType', before: na.tagType, after: nb.tagType });
      }
      for (const prop of [...names].sort()) {
        if (skip(prop)) continue;
        const before = na.props.get(prop);
        const after = nb.props.get(prop);
        if (same(before, after)) continue;
        const c = {
          kind: before === undefined ? 'added' : after === undefined ? 'removed' : 'changed',
          path, target: nb.tagType || na.tagType, setting: prop,
        };
        if (before !== undefined) c.before = before;
        if (after !== undefined) c.after = after;
        const stub = na.stub || nb.stub;
        if (stub && prop === 'typeId') continue;
        const ia = ca && ca.base.get(key(ca.rel, prop));
        const ib = cb && cb.base.get(key(cb.rel, prop));
        if ((ca && ia !== undefined) || (cb && ib !== undefined) || ((ca || cb) && (ca || cb).rel !== '')) {
          if (prop !== 'typeId') {
            c.override = c.kind;
            if (ia !== undefined) c.inheritedBefore = ia;
            if (ib !== undefined) c.inheritedAfter = ib;
            c.takesEffect = !same(before === undefined ? ia : before, after === undefined ? ib : after);
          }
        }
        changes.push(c);
      }
    };

    const walk = (na, nb, pa, pb, path) => {
      const ca = na.stub ? pa && { base: pa.base, rel: pa.rel ? pa.rel + '/' + na.name : na.name } : ctxFor(a, na, pa);
      const cb = nb.stub ? pb && { base: pb.base, rel: pb.rel ? pb.rel + '/' + nb.name : nb.name } : ctxFor(b, nb, pb);
      compareProps(na, nb, ca, cb, path);
      const names = [...new Set([...na.children.keys(), ...nb.children.keys()])].sort();
      for (const name of names) {
        const xa = na.children.get(name);
        const xb = nb.children.get(name);
        const p = path ? path + '/' + name : name;
        if (xa && xb) { walk(xa, xb, ca, cb, p); continue; }
        // Present on one side only. If the definition supplies this member, nothing was added or
        // removed: someone created or cleared overrides on it.
        const there = xa || xb;
        if (has(xa ? cb : ca, name)) {
          const stub = { name, stub: true, tagType: '', props: new Map(), children: new Map() };
          walk(xa || stub, xb || stub, ca, cb, p);
        } else {
          changes.push({ kind: xb ? 'added' : 'removed', path: p, target: there.tagType || 'Tag', setting: null });
        }
      }
    };

    // Two single-tag exports with different names: the user wants those two compared.
    const real = (m) => {
      const t = m.roots.get('_types_');
      return [...m.roots.values()].filter((r) => r !== t).concat(t ? [...t.children.values()] : []);
    };
    const ra = real(a);
    const rb = real(b);
    if (ra.length === 1 && rb.length === 1 && ra[0].name !== rb[0].name && ra[0].tagType === rb[0].tagType) {
      changes.push({ kind: 'changed', path: rb[0].path, target: rb[0].tagType, setting: 'name', before: ra[0].name, after: rb[0].name });
      walk(ra[0], rb[0], null, null, rb[0].path);
    } else {
      const top = (m) => ({ name: '', tagType: '', props: new Map(), children: m.roots });
      walk(top(a), top(b), null, null, '');
    }

    const impacts = findImpacts(a, b, skip);
    const overrides = listOverrides(b, skip, missing);
    missing.forEach((t) => warnings.push('Definition "' + t + '" is not in the export, so overrides on its instances can\'t be told apart from other settings.'));
    const count = (k) => changes.filter((c) => c.kind === k).length;
    return {
      changes, impacts, overrides, warnings,
      summary: {
        changes: changes.length, added: count('added'), removed: count('removed'), changed: count('changed'),
        instancesAffected: impacts.filter((i) => i.inherited.length).length,
        redundantOverrides: overrides.filter((o) => o.redundant).length,
      },
    };
  }

  function topInstances(model) {
    const out = new Map();
    const visit = (n) => {
      if (n.tagType === 'UdtInstance') { out.set(n.path, n); return; }
      if (n.tagType !== 'UdtType') n.children.forEach(visit);
    };
    model.roots.forEach(visit);
    return out;
  }

  function localKeys(node) {
    const out = new Set();
    const visit = (n, rel) => {
      n.props.forEach((v, k) => out.add(key(rel, k)));
      n.children.forEach((c) => visit(c, rel ? rel + '/' + c.name : c.name));
    };
    visit(node, '');
    return out;
  }

  const settingOf = (k) => { const i = k.indexOf(SEP); return { member: k.slice(0, i), setting: k.slice(i + 1) }; };

  function findImpacts(a, b, skip) {
    const out = [];
    const ia = topInstances(a);
    topInstances(b).forEach((nb, path) => {
      const na = ia.get(path);
      if (!na || !findType(a, na.typeId) || !findType(b, nb.typeId)) return;
      const da = inheritedFrom(a, na, []);
      const db = inheritedFrom(b, nb, []);
      const la = localKeys(na);
      const lb = localKeys(nb);
      const inherited = [];
      const shielded = [];
      const changed = [...new Set([...da.keys(), ...db.keys()])].sort().filter((k) => !same(da.get(k), db.get(k)));
      const newMembers = changed.filter((k) => settingOf(k).setting === 'tagType' && da.has(k) !== db.has(k)).map((k) => settingOf(k).member);
      for (const k of changed) {
        const { member, setting } = settingOf(k);
        if (skip(setting)) continue;
        // A member that came or went is one line, not one line per setting.
        if (newMembers.some((m) => member.startsWith(m + '/') || (member === m && setting !== 'tagType'))) continue;
        const entry = { member, setting: newMembers.includes(member) ? null : setting };
        if (da.has(k)) entry.before = da.get(k);
        if (db.has(k)) entry.after = db.get(k);
        if (la.has(k) && lb.has(k)) shielded.push(entry);
        else if (!la.has(k) && !lb.has(k)) inherited.push(entry);
      }
      if (inherited.length || shielded.length) out.push({ path, typeId: nb.typeId, inherited, shielded });
    });
    return out.sort(byPath);
  }

  function listOverrides(model, skip, missing) {
    const out = [];
    const visit = (node, owner, base, rel) => {
      const mine = inherits(node) && !base;
      if (mine) {
        if (!findType(model, node.typeId)) { missing.add(node.typeId); return; }
        base = inheritedFrom(model, node, node.tagType === 'UdtType' ? [node.path] : []);
        owner = node; rel = '';
      } else if (inherits(node) && base) {
        const merged = new Map(base);
        inheritedFrom(model, node, []).forEach((v, k) => { const kk = under(rel, k); if (!merged.has(kk)) merged.set(kk, v); });
        base = merged;
      }
      if (base) {
        node.props.forEach((v, k) => {
          const inh = base.get(key(rel, k));
          // Only settings on members the definition supplies, or that the definition also sets.
          if (k === 'typeId' || skip(k) || (inh === undefined && !base.has(key(rel, 'tagType')))) return;
          const o = { path: node.path, target: owner.tagType, setting: k, value: v, redundant: same(v, inh) };
          if (inh !== undefined) o.inherited = inh;
          // Ignition writes a parameter's data type on every instance, so an equal one is not news.
          if (o.redundant && /^parameters\..*\.dataType$/.test(k)) return;
          out.push(o);
        });
      }
      node.children.forEach((c) => visit(c, owner, base, base ? (rel ? rel + '/' + c.name : c.name) : ''));
    };
    model.roots.forEach((r) => visit(r, null, null, ''));
    return out.sort(byPath);
  }

  const show = (v) => (v === undefined ? '(not set)' : typeof v === 'string' ? JSON.stringify(v) : canonical(v));

  function describe(c) {
    if (c.setting === null) return c.kind + ' ' + c.target;
    let s = c.setting + ': ' + show(c.before) + ' -> ' + show(c.after);
    if (c.override) {
      s += ' [override ' + c.override + (c.kind === 'removed' ? '; now inherits ' + show(c.inheritedAfter) : '') +
        (c.kind === 'added' ? '; definition has ' + show(c.inheritedAfter) : '') + (c.takesEffect ? '' : '; no effect') + ']';
    }
    return s;
  }

  function toMarkdown(r) {
    const cell = (s) => '`' + String(s).replace(/\|/g, '\\|').replace(/`/g, "'").replace(/\r?\n/g, ' ') + '`';
    const L = ['# UDT diff', '', r.summary.changes + ' changes: ' + r.summary.added + ' added, ' + r.summary.removed + ' removed, ' + r.summary.changed + ' changed. ' +
      r.summary.instancesAffected + ' instances affected by definition changes.', ''];
    if (r.warnings.length) L.push('## Warnings', '', ...r.warnings.map((w) => '- ' + w), '');
    if (r.changes.length) {
      L.push('## Changes', '', '| Tag | Setting | Before | After | Override |', '| --- | --- | --- | --- | --- |');
      for (const c of r.changes) {
        L.push('| ' + [cell(c.path), c.setting === null ? c.kind + ' ' + c.target : cell(c.setting),
          c.setting === null ? '' : cell(show(c.before)), c.setting === null ? '' : cell(show(c.after)),
          c.override ? c.override + (c.takesEffect ? '' : ' (no effect)') : ''].join(' | ') + ' |');
      }
      L.push('');
    }
    if (r.impacts.length) {
      L.push('## Instances touched by definition changes', '', '| Instance | Picks up | Kept by its own override |', '| --- | --- | --- |');
      const list = (xs) => xs.map((x) => cell((x.member ? x.member + ' ' : '') + (x.setting === null ? (x.after === undefined ? '(removed)' : '(new)') : x.setting))).join('<br>');
      for (const i of r.impacts) L.push('| ' + cell(i.path) + ' | ' + list(i.inherited) + ' | ' + list(i.shielded) + ' |');
      L.push('');
    }
    return L.join('\n');
  }

  return { parse, load, diff, describe, show, toMarkdown, cleanTypeId };
});
