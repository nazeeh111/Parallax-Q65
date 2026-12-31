'use strict';
const byId = id => document.getElementById(id);
const data = JSON.parse(byId('data').textContent);
const n = data.radios;
const full = (1 << n) - 1;
const bits = Array.from({length:n}, (_,i) => 1 << i);
const members = m => bits.flatMap((bit,i) => m & bit ? [i+1] : []);
const rows = new Map(data.rows.map(r => [r.mask,r]));
const labels = {same:'Same word',withheld:'No word',other:'Different word'};
const count = (number, one, many) => number + ' ' + (number === 1 ? one : many);
const label = k => String(k).padStart(2,'0');
const closest = data.rows.filter(r => r.outcome !== 'same').reverse();
const smallest = data.rows.find(r => r.outcome === 'same').mask;
const maxScore = Math.ceil(Math.max(100,...data.rows.map(r => r.top_score || 0)) / 20) * 20;
const fill = (id,s) => { byId(id).textContent = s; };
function part(tag,text,cls) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function button(parent,action) {
  const btn = part('button');
  parent.append(btn);
  btn.addEventListener('click',action);
  return btn;
}

const demo = data.case === 'faint-000';
fill('source',demo ?
  'Trial faint-000 · Simulated message at −32 dB in recorded telescope noise. All 22 synchronization tones were absent.' :
  data.case ? 'Trial ' + data.case + ' · Simulated message in recorded telescope noise.' :
  data.mode === 'simulation' ? 'Simulated packets · Diagnostic replay of one full-array recovery.' :
  'Field receiver · Diagnostic replay of one full-array recovery.');
fill('method',demo ?
  'Parallax recovered the injected message. No individual search had it on its list. The separate Venus archive experiment found no accepted message.' :
  data.case ? 'The complete array recovered the known injection in the original field study.' :
  'The complete array passed the packet audit before these comparisons. The original word is the reference. Its source and correctness remain unknown.');
fill('digest',data.packet_digest);
fill('limit',maxScore);
byId('floor').style.left = (6900/maxScore) + '%';
byId('break').hidden = !closest.length;
const smallestText = count(data.minimum,'radio','radios');
const guarantee = data.losses === 0 ? 'Even one loss can change the result.' :
  'The word survives every choice of ' + count(data.losses,'lost radio','lost radios') + ' or fewer.';
fill('summary','The smallest match uses ' + smallestText + '. ' + guarantee);

// Find a reversal from the actual results, independent of station labels.
const reversals = [];
for(const [m,r] of rows) {
  if(r.outcome !== 'same') continue;
  bits.forEach((bit,i) => {
    if(!(m & bit) && rows.get(m | bit).outcome === 'withheld') {
      reversals.push({before:m,after:m|bit,radio:label(i+1)});
    }
  });
}
let current = full;
if (reversals.length) {
  const {before,after,radio} = reversals[0];
  byId('flip').hidden = byId('story').hidden = false;
  fill('story','Try a reversal. Start with ' + members(before).map(label).join(' + ') +
    ', then switch radio ' + radio + ' on and off. Both groups had a separate search.');
  byId('flip').addEventListener('click',() => select(current === before ? after : before));
}
const switches = [];
const changes = [];
const chart = [];
for (let i=0;i<n;i++) {
  const toggle = () => select(current ^ bits[i]);
  const btn = button(byId('switches'),toggle);
  btn.setAttribute('aria-label','Radio '+(i+1));
  const state = part('span');
  btn.append(byId('dish').content.cloneNode(true),label(i+1),state);
  switches.push({btn,state});
  const change = button(byId('changes'),toggle);
  changes.push(change);
  const [correct,total] = data.counts[i];
  const row = part('div',null,'row');
  const track = part('div',null,'track');
  const bar = part('span');
  bar.style.width = (100*correct/total) + '%';
  track.append(bar);
  row.append(part('span',count(i+1,'radio','radios'),'label'),track,part('strong',correct+' / '+total));
  byId('chart').append(row);
  chart.push(row);
}

function select(m) {
  if (!rows.has(m)) return;
  current = m;
  const r = rows.get(m);
  const k = members(m).length;
  fill('verdict',labels[r.outcome]);
  const status = {
    'insufficient support':'Too little evidence or too few radios supported the leader.',
    'conflicting messages':'Different groups supported competing messages.',
    'ambiguous list':'Two candidates scored too close together.',
    'insufficient modulation':'The tone order failed the interference check.',
    'insufficient frequency diversity':'The word depended on too few tone frequencies.'
  };
  fill('why',r.outcome === 'same' ?
    (m === full ? 'This is the reference word. Remove radios to test whether the other groups recover it.' :
      'All 77 bits agree with the full array. The receiver had only the selected packets.') :
    r.outcome === 'other' ? 'This group released a different word. It cannot replace the full-array result.' :
    k === 1 ? 'The individual packet search did not release a message.' :
    status[r.status] || 'The receiver withheld the message.');
  fill('size',k+' of '+n+' active');
  fill('bytes',(k*8)+' KiB');
  fill('score',r.top_score == null ? '—' : r.top_score.toFixed(2));
  fill('candidates',r.proposals ?? '—');
  fill('calls',r.calls ?? '—');
  byId('scale').hidden = r.top_score == null;
  byId('bar').style.width = (100*Math.max(0,r.top_score || 0)/maxScore)+'%';
  byId('bar').style.background = r.outcome === 'same' ? 'var(--blue)' : '#8b99a9';
  for(let i=0;i<n;i++) {
    const enabled = Boolean(bits[i] & m);
    const next = rows.get(m ^ bits[i]);
    const {btn,state} = switches[i];
    btn.setAttribute('aria-pressed',String(enabled));
    state.textContent = enabled ? 'On' : 'Off';
    btn.disabled = !next;
    const change = changes[i];
    change.disabled = !next;
    const action = (enabled ? 'Remove ' : 'Add ') + label(i+1);
    change.replaceChildren(action,part('span',next ? labels[next.outcome] : 'Last radio'));
    change.classList.toggle('match',next?.outcome === 'same');
    chart[i].classList.toggle('active',k === i+1);
  }
  byId('swap').disabled = m === full;
  if (reversals.length) {
    const first = reversals[0];
    fill('flip',m === first.before ? 'Add radio '+first.radio :
      m === first.after ? 'Remove radio '+first.radio : 'Try a reversal');
  }
}
byId('swap').addEventListener('click',() => {
  // Prefer a change of verdict at fixed bandwidth. Resolve ties by mask order.
  const around = data.rows.filter(r => members(r.mask).length === members(current).length &&
    members(r.mask ^ current).length === 2);
  const next = around.find(r => r.outcome !== rows.get(current).outcome) ||
    around.find(r => r.mask > current) || around[0];
  if(next) select(next.mask);
});
byId('minimum').addEventListener('click',() => select(smallest));
byId('all').addEventListener('click',() => select(full));
byId('break').addEventListener('click',() => { if(closest.length) select(closest[0].mask); });
byId('download').addEventListener('click',() => {
  const file = new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'});
  const a = part('a');
  a.href = URL.createObjectURL(file);
  a.download = 'subsets.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href),1000);
});
select(full);
