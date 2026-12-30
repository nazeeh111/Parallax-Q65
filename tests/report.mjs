// Unit tests for the offline report. This is a minimal in-memory DOM double.
// The renderer accepts JSON evidence and creates text nodes without HTML parsing.
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const template = readFileSync(new URL('../field/report.html', import.meta.url), 'utf8');
const source = readFileSync(new URL('../field/report.js', import.meta.url), 'utf8');
assert.equal(template.match(/__EVIDENCE__/g).length, 1);
assert.equal(template.match(/__BEHAVIOR__/g).length, 1);
assert.ok(!/(?:src|href)="(?:http|\/\/)/i.test(template));
assert.ok(!/innerHTML|fetch\(|eval\(|document\.write/.test(source));

class Node {
  constructor(name) {
    this.tagName = name.toUpperCase();
    this.dataset = {};
    this.attrs = {};
    this.style = {};
    this.value = '';
    this.hidden = true;
    this.nodes = [];
    this.handlers = {};
    this.classList = {toggle: (k,v) => this[k] = v};
  }
  set textContent(v) { this.nodes = [String(v)]; }
  get textContent() { return this.nodes.map(x => x instanceof Node ? x.textContent : x).join(''); }
  setAttribute(k, v) { this.attrs[k] = v; }
  append(...items) { this.nodes.push(...items); }
  addEventListener(k, f) { this.handlers[k] = f; }
  click() { if (this.handlers.click) this.handlers.click(); }
  replaceChildren(...items) { this.nodes = items; }
  querySelector(name) { return this.nodes.find(x => x.tagName === name.toUpperCase()); }
}
function render(data) {
  const ids = {};
  for (const [,el,id] of template.matchAll(/<(\w+)[^>]*\bid="(\w+)"/g)) {
    assert.ok(!ids[id], 'duplicate id '+id);
    ids[id] = new Node(el);
  }
  ids.verification.append(new Node('summary'));
  ids.data.textContent = JSON.stringify(data);
  const document = {
    getElementById: name => ids[name],
    createElement: name => new Node(name),
    querySelectorAll: text => {
      assert.equal(text,'[data-index]');
      return [...ids.items.nodes,...ids.symbol.nodes,...ids.aligned.nodes];
    }
  };
  let downloaded;
  let revoked;
  const URL = {createObjectURL: blob => { downloaded=blob; return 'blob:local'; },
    revokeObjectURL: url => { revoked=url; }};
  runInNewContext(source, {document,Blob,URL,setTimeout: f=>f()});
  return {ids, save: async () => {
    ids.export.click();
    assert.equal(revoked,'blob:local');
    return JSON.parse(await downloaded.text());
  }};
}
const prototype = {
  status:'recovered', score:82, margin:40, bits:'0'.repeat(77), text:'<example>',
  checks:{bytes:16384,packets:2,unique_verified_proposals:30,crc12:[0,0]},
  stations: [0,1].map(i=>({
    index:i,issues:[],slots:'p'.repeat(22)+'a'.repeat(63),live_fraction:1-i*.1,
    local:{frequency_hz:1,offset_s:0,drift_hz_s:0,pilot:5},
    guided:{frequency_hz:1.5,offset_s:1,drift_hz_s:.012},
    selected:{frequency_hz:1.5,offset_s:1,drift_hz_s:.012},vote:40+2*i,evidence:43,
    omitted_same:true,omit_recovered:true,witness_p:1/1024
  }))
};
const {ids,save} = render(prototype);
assert.equal(ids.verdict.textContent,'Common word recovered');
assert.equal(ids.symbol.nodes[1].nodes[1].nodes.length,85);
assert.equal(ids.aligned.nodes.length,2);
assert.match(ids.payload.textContent,/<example>/);
ids.choice.nodes[1].click();
assert.match(ids.ticks.textContent,/2 s$/);
ids.choice.nodes[2].click();
assert.match(ids.ticks.textContent,/Hz\/s$/);
ids.symbol.nodes[1].click();
assert.match(ids.detail.textContent,/Radio 02/);
ids.filter.value='11';
ids.filter.handlers.input();
assert.match(ids.detail.textContent,/No matching/);
ids.filter.value='01';
ids.filter.handlers.input();
assert.equal(ids.items.nodes.length,1);
ids.aligned.nodes[1].click();
assert.equal(ids.filter.value,'');
ids.columns.nodes[0].nodes[0].nodes[0].click();
assert.equal(ids.items.nodes[0].dataset.index,1);
assert.deepEqual(await save(),prototype);
for (const status of ['conflicting messages','insufficient support','ambiguous list','insufficient modulation','insufficient frequency diversity']) {
  const other=render({...prototype,status,bits:null,text:null,score:null,margin:null});
  assert.ok(!other.ids.payload.textContent.includes(prototype.bits));
  assert.match(other.ids.finding.textContent,/released/);
}
for (const file of process.argv.slice(2)) {
  const data=JSON.parse(readFileSync(file,'utf8'));
  const test=render(data);
  if (data.replication) {
    assert.match(test.ids.notice.textContent,/Public trial/);
    assert.match(test.ids.detail.textContent,/full-precision radio/);
    assert.ok(test.ids.deletion.hidden);
  }
  assert.equal(test.ids.items.nodes.length,data.stations.length);
  assert.equal(test.ids.aligned.nodes.length,data.stations.length);
  assert.equal(test.ids.symbol.nodes.length,data.stations.length);
  if (data.frequency_loss) {
    assert.equal(test.ids.lossbars.nodes.length,65);
    assert.equal(test.ids.remove.value,'3');
    assert.match(test.ids.lossstate.textContent,/^Pass/);
    test.ids.firstFail.click();
    assert.equal(Number(test.ids.remove.value),data.diversity.radius+1);
    assert.match(test.ids.lossstate.textContent,/^Fail/);
    test.ids.remove.value=String(data.diversity.radius);
    test.ids.remove.handlers.input();
    assert.match(test.ids.lossstate.textContent,/^Pass/);
    test.ids.items.nodes[1].click();
    assert.match(test.ids.localtest.textContent,/Radio 02/);
    test.ids.actual.click();
    assert.equal(test.ids.remove.value,'3');
  }
  for (const row of test.ids.symbol.nodes) {
    row.click();
    assert.equal(row.nodes[1].nodes.length,85);
    assert.ok(!/NaN|undefined/.test(test.ids.detail.textContent));
  }
  assert.deepEqual(await test.save(),data);
}
console.log('Report logic passed for all verdicts and',process.argv.length-2,'supplied examples.');
