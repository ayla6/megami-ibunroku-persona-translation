'use strict';
/* A Rev 1 disc asked for a PPF (webpatcher/app.js): the page must write the
 * converted Rev 0 disc with the plain name and cue and build the PPF against
 * that disc - never hand over a "(Modded)" disc instead of the PPF. The page
 * is loaded the way a browser script makes it, with the folder and the worker
 * stubbed, so only the routing and the names are under test.
 *
 *     node tools/tests/webpatcher_rev1_ppf.js webpatcher/app.js
 *
 * Exits non-zero on the first failed check.
 */

const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const path = process.argv[2];
let source = fs.readFileSync(path, 'utf8').replace(/\ninit\(\);\s*$/, '\n');
source += '\n;globalThis.__test = {state, apply, status, loadFolder, addHistory,'
    + ' reportPatch, convertedPpfIntoFolder, convertedPpfDownload};\n';

const written = new Map();      // name -> bytes
const calls = [];               // every apply() and history entry
const statuses = [];
let shown = null;               // the #results children

const folder = {
  name: 'discs',
  async getFileHandle(name) {
    return {
      _name: name,
      async getFile() {
        if (!written.has(name)) throw new DOMException('missing', 'NotFoundError');
        return new File([written.get(name)], name);
      },
      async createWritable() {
        return {
          async write(blob) { written.set(name, Buffer.from(await blob.arrayBuffer())); },
          async close() {},
        };
      },
    };
  },
  async removeEntry(name) { written.delete(name); },
  async queryPermission() { return 'granted'; },
  async requestPermission() { return 'granted'; },
};

const sandbox = {
  console, Buffer, File, Blob, DOMException, setTimeout, clearTimeout,
  MODPACK: {parseMods: text => text.split(',').filter(Boolean).map(label => [label, []])},
  sameOptions: () => false,
  document: {
    createElement: () => ({children: [], appendChild(child) { this.children.push(child); },
                           querySelector: () => ({addEventListener() {}}),
                           replaceChildren() {}, addEventListener() {}}),
    getElementById: id => id === 'results'
        ? {replaceChildren: (...nodes) => {
            shown = nodes.map(node => node.children?.[0]?.download || node.textContent);
          }, dataset: {}, hidden: true}
        : {replaceChildren() {}, dataset: {}, hidden: true},
  },
  localStorage: {getItem: () => null, setItem() {}, removeItem() {}},
  URL: {createObjectURL: () => 'blob:x', revokeObjectURL() {}},
  Worker: function () { throw new Error('no worker in this test'); },
  window: {addEventListener() {}, showDirectoryPicker: null},
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
sandbox.CONVERSION = {layer: 'rev1-to-rev0.p1mod', sha1: 'f'.repeat(40)};
vm.runInContext(source, sandbox);
const app = sandbox.__test;

const REV1 = 'Megami Ibunroku - Persona - Be Your True Mind (Japan) (Rev 1).bin';
const CONVERTED = 'Megami Ibunroku - Persona - Be Your True Mind (Japan)';

app.state.rows = [
  {layer: 'base.p1mod', kind: 'base', label: 'base', choices: '',
   source_bytes: '699705888', source_chd_sha1: '', release: '2026-12-01', sha1: 'b'.repeat(40)},
  {layer: 'opt.p1mod', kind: 'option', label: 'opt', choices: '', requires: '',
   release: '2026-12-01', sha1: 'c'.repeat(40)},
];
app.state.labels = ['opt'];
app.state.ownMods = [];
app.state.folder = folder;
app.state.fromFolder = true;
app.state.source = {name: REV1, size: 699672960};
app.state.rev = 1;
app.state.running = true;

/* The two worker runs: the conversion writes the disc straight into the
 * target handle; the PPF is handed back as a Blob. */
sandbox.apply = async (src, ppf, description, labels, target, convert, mods) => {
  calls.push({name: src.name, ppf, target: target && target._name, convert, mods});
  if (!ppf) {
    if (target) written.set(target._name, Buffer.from('converted disc'));
    return {blob: new Blob([Buffer.from('converted disc')])};
  }
  return {ppf: new Blob([Buffer.from('ppf bytes')])};
};
sandbox.loadFolder = async () => { calls.push({refreshed: true}); };
sandbox.status = message => statuses.push(message);
sandbox.addHistory = entry => calls.push({history: entry});
sandbox.reportPatch = () => {};

const applied = () => calls.filter(call => call.name);

(async () => {
  await app.convertedPpfIntoFolder(['opt']);

  // the converted disc is the plain Rev 0 name, and it is not the source
  assert.deepStrictEqual([...written.keys()].sort(), [
    CONVERTED + '.bin', CONVERTED + '.cue', CONVERTED + '.ppf', CONVERTED + '.ppf.txt',
  ]);
  assert.ok(![...written.keys()].some(name => /\(Rev 1\)|\(Modded\)/.test(name)),
            'no revision marker or (Modded) in the written names');

  // the cue is the plain one build_disc.py writes: no REM lines, no mods
  const cue = written.get(CONVERTED + '.cue').toString();
  assert.strictEqual(cue, `FILE "${CONVERTED}.bin" BINARY\n`
      + '  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n');
  assert.ok(!/^REM /m.test(cue), 'the converted disc cue carries no REM lines');

  // conversion first (no mods), then the PPF from the converted disc
  assert.deepStrictEqual(applied().map(call => [call.name, call.ppf, call.convert, call.mods]), [
    [REV1, false, true, false],
    [CONVERTED + '.bin', true, undefined, undefined],
  ]);
  assert.strictEqual(applied()[0].target, CONVERTED + '.bin');
  assert.ok(statuses.at(-1).startsWith(`The Rev 1 disc was converted to ${CONVERTED}.bin`));

  const history = calls.filter(call => call.history).map(call => call.history);
  assert.strictEqual(history.length, 1);
  assert.strictEqual(history[0].kind, 'ppf');
  assert.strictEqual(history[0].source, 'Rev 1');
  assert.strictEqual(history[0].file, CONVERTED + '.ppf');

  // a later run finds the converted disc and only builds the PPF from it
  calls.length = 0;
  statuses.length = 0;
  sandbox.fileIn = async (dir, name) => name === CONVERTED + '.bin'
      ? {name, size: 699705888} : null;
  await app.convertedPpfIntoFolder(['opt']);
  assert.deepStrictEqual(applied().map(call => call.name), [CONVERTED + '.bin']);
  assert.strictEqual(applied()[0].ppf, true);
  assert.ok(statuses.at(-1).includes('alongside the converted disc'));

  // a file of that name that is not the Rev 0 disc is the player's own:
  // it is refused, never converted over
  calls.length = 0;
  sandbox.fileIn = async (dir, name) => name === CONVERTED + '.bin'
      ? {name, size: 1234} : null;
  await assert.rejects(app.convertedPpfIntoFolder(['opt']), /is not the Rev 0 disc/);
  assert.deepStrictEqual(applied(), []);
  calls.length = 0;
  sandbox.fileIn = async (dir, name) => name === CONVERTED + '.bin'
      ? {name, size: 699705888} : null;
  const ppfRun = sandbox.apply;
  sandbox.apply = async (src, ppf, ...rest) => {
    if (ppf) throw new Error('DISC.BIN is not the file the base layer was made for');
    return ppfRun(src, ppf, ...rest);
  };
  await assert.rejects(app.convertedPpfIntoFolder(['opt']), /is not the Rev 0 disc/);
  assert.ok(!applied().some(call => !call.ppf), 'nothing was converted over it');
  sandbox.apply = ppfRun;

  // without a folder, the PPF is the first download and the converted disc
  // comes with it (the PPF patches that disc, not the Rev 1 original)
  app.state.folder = null;
  app.state.fromFolder = false;
  shown = null;
  calls.length = 0;
  await app.convertedPpfDownload(['opt']);
  assert.deepStrictEqual(shown, [
    CONVERTED + '.ppf',
    CONVERTED + '.ppf.txt',
    CONVERTED + '.bin',
    CONVERTED + '.cue',
    'A PPF cannot turn the Rev 1 disc into Rev 0 (that would make the file'
      + ' longer), so the disc was converted to Rev 0 first. The PPF patches'
      + ' that converted disc, which is in the downloads too - keep it.',
  ]);
})().catch(err => {
  console.error(err);
  process.exit(1);
});
