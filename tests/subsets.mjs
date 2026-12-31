// Exercise every radio switch in every nonempty configuration.
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { Node } from './dom.mjs';

const source = readFileSync(new URL('../analysis/subsets.js',import.meta.url),'utf8');
assert.ok(!/innerHTML|fetch\(|eval\(|document\.write/.test(source));
const html = readFileSync(new URL('../docs/subsets.html',import.meta.url),'utf8');
assert.ok(html.includes(source) && html.includes("default-src 'none'"));
const parse = page => JSON.parse(page.split('id="data" type="application/json">')[1].split('</script>')[0]);
async function exercise(data) {
  const el = {};
  for(const [,name,id] of html.matchAll(/<(\w+)[^>]*\bid="(\w+)"/g)) {
    assert.ok(!el[id], 'duplicate ID '+id);
    el[id]=new Node(name);
  }
  el.dish.content={cloneNode:()=>new Node('svg')};
  el.data.textContent=JSON.stringify(data);
  let blob,revoked;
  const context = {
    Blob, setTimeout: f=>f(), document:{getElementById:id=>el[id],createElement:t=>new Node(t)},
    URL:{createObjectURL:b=>{blob=b;return 'blob:local';},revokeObjectURL:x=>{revoked=x;}}
  };
  runInNewContext(source,context);
  const rows = new Map(data.rows.map(r=>[r.mask,r]));
  const mask = () => el.switches.nodes.reduce((m,b,i)=>m+(b.attrs['aria-pressed']==='true'?2**i:0),0);
  const check = m => {
    const r = rows.get(m);
    assert.equal(mask(),m);
    const k = m.toString(2).replaceAll('0','').length;
    assert.equal(el.verdict.textContent,{same:'Same word',withheld:'No word',other:'Different word'}[r.outcome]);
    assert.equal(el.bytes.textContent,(k*8)+' KiB');
    assert.equal(el.score.textContent,r.top_score==null?'—':r.top_score.toFixed(2));
    assert.equal(el.calls.textContent,String(r.calls ?? '—'));
    assert.equal(el.chart.nodes[k-1].active,true);
  };
  for (const m of rows.keys()) {
    el.all.click();
    for(let i=0;i<data.radios;i++) if(!(m & (1<<i))) el.switches.nodes[i].click();
    check(m);
    for(let i=0;i<data.radios;i++) {
      const next = m ^ (1<<i);
      assert.equal(el.changes.nodes[i].disabled,!next);
      assert.equal(el.switches.nodes[i].disabled,!next);
      if(!next) continue;
      el.changes.nodes[i].click();
      check(next);
      el.switches.nodes[i].click();
      check(m);
    }
    if (!el.swap.disabled) {
      el.swap.click();
      assert.equal((mask()^m).toString(2).replaceAll('0','').length,2);
      assert.equal(mask().toString(2).replaceAll('0','').length,m.toString(2).replaceAll('0','').length);
    }
  }
  el.minimum.click();
  assert.equal(rows.get(mask()).outcome,'same');
  if (data.case==='faint-000') {
    check(38);
    el.break.click();
    check(115);
    el.flip.click();
    check(70);
    el.flip.click();
    check(86);
    el.flip.click();
    check(70);
  }
  el.download.click();
  assert.deepEqual(JSON.parse(await blob.text()),data);
  assert.equal(revoked,'blob:local');
  console.log('All switches checked across',rows.size,'groups for',data.case ?? data.mode);
}
await exercise(parse(html));
for (const file of process.argv.slice(2)) await exercise(JSON.parse(readFileSync(file,'utf8')));
