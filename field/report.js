// Render only the sealed evidence, with no network requests or dynamic HTML.
(() => {
  "use strict";
  const get = id => document.getElementById(id);
  const d = JSON.parse(get("data").textContent);
  const rows = d.stations, n = rows.length, ok = Boolean(d.bits);
  // Display the exact two-digit packet number used on disk.
  const radio = r => "Radio " + String(r.index + 1).padStart(2, "0");
  const count = f => rows.filter(f).length;
  const num = (v, precision = 1) => v == null ? "—" : v.toFixed(precision).replace("-", "−");
  const unit = (v, suffix, precision) => v == null ? "—" : num(v, precision) + " " + suffix;
  const chosen = r => r.selected || r.guided;
  const occurrences = (s, c) => s.split(c).length - 1;
  const make = (tag, text, css) => {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (css) el.className = css;
    return el;
  };
  const button = (label, action, cls) => {
    const el = make("button", label, cls);
    el.type = "button";
    el.addEventListener("click", action);
    return el;
  };
  const status = {
    recovered: "Common word recovered",
    "conflicting messages": "Conflicting messages",
    "insufficient support": "Insufficient support",
    "insufficient modulation": "Too little evidence of changing tones",
    "insufficient frequency diversity": "Evidence depends on too few frequencies",
    "ambiguous list": "Two candidates too close"
  };
  const why = {
    "conflicting messages": "The radios disagree. No common payload was released.",
    "insufficient support": "The array score or station count fell short. No payload was released.",
    "insufficient modulation": "The candidate did not distinguish ordered data from a persistent line. No payload was released.",
    "insufficient frequency diversity": "Removing up to three helpful frequencies per radio left too little ordered evidence. No payload was released.",
    "ambiguous list": "The best two word scores are less than 10 units apart. No payload was released."
  };
  const agreeing = count(r => r.vote >= 3);
  const drops = count(r => r.omitted_same);
  const solo = count(r => r.solo);
  get("verdict").textContent = status[d.status];
  get("finding").textContent = ok ?
    agreeing + " of " + n + " radios support the same 77 bits. The checksum and independent encoder agree." :
    why[d.status];
  get("notice").textContent = (d.simulation ? "Simulated " + d.simulation + " example. " : "Field receiver. ") +
    (d.simulation_check === "77 of 77 bits" ? "All 77 bits match the generated word. " : "") +
    "This receiver score alone cannot establish a sky detection.";
  get("notice").hidden = false;
  if (d.replication) {
    const t = d.replication, m = t.comparison;
    const match = t.mismatches.length ? "Different fields · " + t.mismatches.join(", ") :
      "All published measurements reproduced.";
    const actual = m.menu_near == null ?
      (ok ? "False release on a control." : "Control with no common target.") :
      (m.exact ? "All 77 injected bits matched." : ok ? "Wrong word." : "Missed the injected word.");
    get("notice").textContent = "Public trial " + t.case +
      " · Recorded noise, simulated test. Frozen field receiver before interference safeguards. " +
      actual + " " + match + " This is not a Venus reception.";
    if (m.exact) get("finding").textContent += m.strict_network_only ?
      " No raw or packet solo vetoed this network-only result." :
      " An individual radio triggered the solo veto.";
  }
  function metric(label, value) {
    const box = make("div", null, "metric box");
    box.append(make("span", label, "hint"), make("strong", value));
    get("metrics").append(box);
  }
  metric("Best array score", num(d.score));
  metric("Solo decodes", solo + " of " + n);
  if (ok) metric("Same word after omission", drops + " of " + n);
  else metric("Verified candidates", d.checks.unique_verified_proposals.toLocaleString("en-US"));
  metric("Total transfer", d.checks.bytes / 1024 + " KiB");
  const symbols = {p: "Pilot slot", d: ok ? "Below fifth" : "Data", "-": "Gap"};
  if (ok) Object.assign(symbols, {a: "First choice", b: "Ranks 2–5"});
  function key(id, cls, title) {
    const k = make("span");
    k.append(make("i", null, cls), title);
    get(id).append(k);
  }
  for (const k of (ok ? "abdp-" : "dp-")) key("legend", k === "-" ? "gap" : k, symbols[k]);
  key("alignLegend", "from", "First local peak");
  key("alignLegend", "to", ok ? "Selected for word" : d.modulation ? "Tested peak" : "Guided by peers");
  let active = 0, order = 0, direction = 1;
  const curve = ok && d.frequency_loss;
  const loss = get("remove");
  const columns = [];
  function showLoss(value) {
    if (!curve) return;
    const selected = Number(value);
    loss.value = String(selected);
    const passing = selected <= d.diversity.radius;
    const word = selected === 1 ? " tone" : " tones";
    const sites = curve.stations.filter(x => x[selected] >= 1.5).length;
    get("dropped").textContent = selected + word;
    loss.setAttribute("aria-valuetext", selected + word + " per radio");
    get("lossstate").textContent = (passing ? "Pass" : "Fail") + " · " +
      num(curve.array[selected], 2) + " against 5 required";
    get("support").textContent = sites + " of " + n +
      " radios reach 1.5 individually. At least two must reach it.";
    get("localtest").textContent = radio(rows[active]) + " scores " +
      num(curve.stations[active][selected], 2) + " after these removals.";
    columns.forEach((item, i) => item.classList.toggle("selected", i === selected));
  }
  if (curve) {
    get("deletion").hidden = false;
    get("limit").textContent = "Passes through " + d.diversity.radius + " frequencies per radio";
    const top = Math.max(5, curve.array[0]);
    curve.array.forEach((x, i) => {
      const bar = make("i", null, i <= d.diversity.radius ? "pass" : "");
      bar.style.height = Math.max(2, 100 * x / top) + "%";
      columns.push(bar);
      get("lossbars").append(bar);
    });
    get("firstFail").addEventListener("click", () => showLoss(d.diversity.radius + 1));
    get("actual").addEventListener("click", () => showLoss(d.diversity.budget));
    loss.addEventListener("input", () => showLoss(loss.value));
    showLoss(d.diversity.budget);
  }
  const visible = r => radio(r).toLowerCase().includes(get("filter").value.trim().toLowerCase());
  const select = i => {
    if (!visible(rows[i])) {
      get("filter").value = "";
      table();
    }
    active = i;
    highlight();
  };
  const track = (r, label) => {
    const el = button(radio(r), () => select(r.index), "track");
    el.setAttribute("aria-label", radio(r) + ", " + label);
    el.setAttribute("aria-controls", "detail");
    el.dataset.index = r.index;
    return el;
  };
  for (const r of rows) {
    const counts = Object.keys(symbols).map(c => occurrences(r.slots, c) + " " + symbols[c].toLowerCase());
    const row = track(r, counts.join(", "));
    const strip = make("span", null, "strip");
    strip.setAttribute("aria-hidden", "true");
    Array.from(r.slots).forEach((c, i) => {
      const block = make("i", null, c === "-" ? "gap" : c);
      block.title = "Slot " + (i + 1) + " · " + symbols[c];
      strip.append(block);
    });
    row.append(strip);
    get("symbol").append(row);
  }
  const axes = [
    ["Frequency", "frequency_hz", 9, "Hz", 3],
    ["Time", "offset_s", 2, "s", 3],
    ["Drift", "drift_hz_s", 0.014, "Hz/s", 4]
  ];
  const tabs = axes.map(([label], i) => button(label, () => plot(i)));
  get("choice").append(...tabs);
  function plot(i) {
    const [,prop,extent,suffix,precision] = axes[i];
    tabs.forEach((b, j) => b.setAttribute("aria-pressed", String(i === j)));
    get("aligned").replaceChildren();
    get("ticks").replaceChildren();
    for (let tick = -2; tick <= 2; ++tick) {
      const v = extent * tick / 2;
      const s = (v < 0 ? "−" : "") + Number(Math.abs(v).toFixed(3));
      get("ticks").append(make("span", s + (tick === 2 ? " " + suffix : "")));
    }
    const pos = v => 50 + v * 50 / extent;
    for (const r of rows) {
      const x = r.local[prop], y = chosen(r)[prop];
      const label = unit(x, suffix, precision) + " to " + unit(y, suffix, precision);
      const el = track(r, label);
      el.title = label;
      const chart = make("span", null, "alignplot");
      const mark = (cls, left, width) => {
        const m = make("span", null, cls);
        m.style.left = left + "%";
        if (width != null) m.style.width = width + "%";
        chart.append(m);
      };
      [0, 25, 50, 75, 100].forEach(v => mark("tick", v));
      mark("measure", pos(Math.min(x, y)), Math.abs(pos(y) - pos(x)));
      mark("from", pos(x));
      mark("to", pos(y));
      el.append(chart);
      get("aligned").append(el);
    }
    highlight();
  }
  const soloStatus = r => !r.solo ? "None" : !ok ? "Decoded" : r.solo_same ? "Same" : "Other";
  const omission = r => !r.omit_recovered ? "No word" : !ok ? "Decoded" : r.omitted_same ? "Same" : "Other";
  const cols = [
    ["Station", r => r.index, radio],
    ["Live time", r => r.live_fraction, r => unit(120 * r.live_fraction, "s")],
    ["Time error", r => chosen(r).offset_s, r => unit(chosen(r).offset_s, "s", 3)],
    ["Carrier error", r => chosen(r).frequency_hz, r => unit(chosen(r).frequency_hz, "Hz", 3)],
    ...(ok ? [["Vote", r => r.vote, r => num(r.vote)]] : [["Pilot score", r => r.local.pilot, r => num(r.local.pilot)]]),
    ["Solo", soloStatus, soloStatus],
    ["Without it", omission, omission]
  ];
  const head = make("tr");
  const headers = cols.map(([title], i) => {
    const th = make("th");
    const b = button(title, () => {
      direction = order === i ? -direction : 1;
      order = i;
      table();
      highlight();
    }, "sort");
    th.append(b);
    head.append(th);
    return [th, b];
  });
  get("columns").append(head);
  function table() {
    headers.forEach(([th, b], i) => {
      th.setAttribute("aria-sort", order !== i ? "none" : direction === 1 ? "ascending" : "descending");
      b.textContent = cols[i][0] + (i === order ? direction === 1 ? " ↑" : " ↓" : "");
    });
    const accessor = cols[order][1];
    const matches = rows.filter(visible).sort((a, b) => {
      const x = accessor(a), y = accessor(b);
      return direction * (x < y ? -1 : x > y ? 1 : 0) || a.index - b.index;
    });
    get("items").replaceChildren();
    for (const r of matches) {
      const tr = make("tr");
      tr.dataset.index = r.index;
      tr.addEventListener("click", () => select(r.index));
      cols.forEach(([title, , render], j) => {
        const td = make("td");
        td.dataset.label = title;
        if (j === 0) {
          const btn = button(render(r), () => select(r.index));
          btn.setAttribute("aria-controls", "detail");
          td.append(btn);
        } else td.textContent = render(r);
        if (td.textContent === "Other" || (title === "Vote" && r.vote < 0)) td.className = "warning";
        tr.append(td);
      });
      get("items").append(tr);
    }
    if (!visible(rows[active])) active = matches.length ? matches[0].index : 0;
  }
  function highlight() {
    const r = rows[active], found = visible(r);
    if (curve) {
      showLoss(loss.value);
      get("localtest").hidden = !found;
    }
    document.querySelectorAll("[data-index]").forEach(t => {
      const current = found && Number(t.dataset.index) === active;
      if (t.tagName === "BUTTON") t.setAttribute("aria-pressed", String(current));
      else t.classList.toggle("chosen", current);
    });
    const panel = get("detail");
    if (!found) {
      panel.replaceChildren(make("p", "No matching radios. Clear the search to see every station."));
      return;
    }
    const z = chosen(r);
    panel.replaceChildren(make("h3", radio(r) + " · " + (r.issues.join(" · ") || "No flags")));
    const fmt = x => unit(x.offset_s, "s", 3) + ", " + unit(x.frequency_hz, "Hz", 3) +
      " and " + unit(x.drift_hz_s, "Hz/s", 4);
    panel.append(make("p", "The first local peak was at " + fmt(r.local) + ". " +
      (ok ? "The recovered word favors " : d.modulation ? "The vetoed track was at " : "The other stations suggest ") + fmt(z) + "."));
    if (ok) {
      const ranks = occurrences(r.slots, "a") + occurrences(r.slots, "b");
      const exposure = ranks + occurrences(r.slots, "d");
      panel.append(make("p", "The recovered tone ranked in the top five in " + ranks + " of " + exposure +
        " usable data slots. This radio contributed " + num(r.vote) + " points from " + num(r.evidence) +
        " units of log evidence."));
      const witness = r.omitted_same ?
        "The others found the same word. " + Math.round(r.witness_p * 1024 - 1) +
        " of 1,023 scrambled tone sequences scored at least as well on this radio." :
        "The remaining array did not confirm this word on its own.";
      panel.append(make("p", witness + " This check does not contribute a vote."));
    } else {
      panel.append(make("p", "No word was accepted. The chart shows pilot positions, data coverage and gaps only."));
    }
    if (d.replication) {
      const a = d.replication.station_checks[r.index];
      const describe = key => {
        if (a[key+"_release"]) return "accepted a word";
        if (a[key+"_convergence"]) return "converged on a valid proposal";
        if (a[key+"_target_listed"]) return "listed the target without accepting it";
        return a[key+"_target_listed"] == null ? "did not accept a word" : "never listed the target";
      };
      panel.append(make("p", "The full-precision radio " + describe("raw") +
        ". Its packet alone " + describe("packet") + "."));
      if (a.local_menu_near != null) {
        panel.append(make("p", (a.local_menu_near ? "A local pilot solution was" : "No local pilot solution was") +
          " within ⅓ s and 0.6 Hz of the injected track. The evaluator checked this after decoding."));
      }
    }
    if (r.packet_sha256) panel.append(make("p","Packet receipt · " + r.packet_sha256.slice(0,16) + "…"));
  }
  get("filter").addEventListener("input", () => { table(); highlight(); });
  get("controls").hidden = false;
  table();
  plot(0);
  const check = get("verification");
  check.hidden = false;
  if (ok) {
    get("payload").append(make("p",
      (d.fixed_same ? "Fixing one local alignment recovered the same word. " : "A single fixed alignment did not recover this word. ") +
      (d.lattice_same ? "The data-only search recovered it." : "The data-only search did not independently return it.")));
    if (d.text) get("payload").append(make("h3", d.text));
    get("payload").append(make("code", d.bits), make("p",
      "Both encoders agree on the 63 transmitted symbols. The 12 checksum bits form the two six-bit values " +
      d.checks.crc12.join(" and ") + "."));
  } else check.querySelector("summary").textContent = "Search and verification";
  get("payload").append(make("p",
    "The search produced " + d.checks.unique_verified_proposals.toLocaleString("en-US") +
    " unique verified proposals. A common word needs a majority, at least 69 points and a lead of 10 over any runner-up. " +
    (d.margin === null ? "There was no runner-up." : "The measured lead was " + num(d.margin) + ".")));
  get("payload").append(make("p",
    "The vote is a natural-log score. The receiver allows an absent signal and caps each contribution at 43. " +
    "A vote of at least 3 counts as support. Omission reruns a smaller decoder using the remaining radios. " +
    "The scrambled-tone comparison is a diagnostic and cannot measure the false-alarm rate of the search."));
  if (d.modulation) {
    const g = d.modulation;
    get("payload").append(make("p", "The order of the data tones scored " + num(g.agreement) +
       " against a threshold of 5. " + g.support +
       " radios met the individual threshold of 1.5. At least two are required. This veto cannot increase the word score."));
  }
  if (d.diversity) {
    const g = d.diversity;
    get("payload").append(make("p", "Worst case after removing up to three tone frequencies per radio · " +
      num(g.agreement, 2) + " for the array, " + g.support +
      " radios at or above 1.5. This checks the selected order only. It does not rerun the decoder."));
  }
  get("foot").textContent = "All offsets are relative to the local model. Each radio supplied 8,192 bytes. " +
    "This offline report contains derived measurements only.";
  get("export").hidden = false;
  get("export").addEventListener("click", () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2) + "\n"], {type:"application/json"}));
    const link = make("a");
    link.href = url;
    link.download = d.replication ? "witness.json" : "decision.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
})();
