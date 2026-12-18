// 展覽館頻寬分配模擬：從 /api/stream（SSE）接收每秒的結果並畫出來。
{
  const $ = s => document.querySelector(s);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const CAP = 100; // 長條全長 = 交換器埠 100M

  let info, meta, es = null, t = 0, T = 600, speed = 5, playing = false;
  let hist = [[], []]; // 每秒的累計卡頓組秒
  const sides = [$("#side0"), $("#side1")];

  const typeOf = k => info.types.find(x => x.key === k) || {label: k, elastic: false};

  function fillSelects() {
    $("#scenario").innerHTML = info.scenarios.map(s => `<option value="${esc(s.key)}">${esc(s.desc)}</option>`).join("");
    const opts = info.policies.map(p => `<option value="${esc(p.key)}">${esc(p.label)}</option>`).join("");
    $("#left").innerHTML = opts;
    $("#right").innerHTML = opts;
    $("#scenario").value = "3_all_100";
    $("#left").value = "htb";
    $("#right").value = "evolve_adm";
  }

  function setSpeed(v) {
    speed = v;
    document.querySelectorAll("[data-speed]").forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.speed === v)));
  }

  function connect(from) {
    if (es) es.close();
    hist = hist.map(h => h.slice(0, from));
    const q = new URLSearchParams({scenario: $("#scenario").value, left: $("#left").value,
      right: $("#right").value, from, speed});
    es = new EventSource("/api/stream?" + q);
    playing = true;
    $("#play").textContent = "暫停";
    es.addEventListener("meta", e => onMeta(JSON.parse(e.data), from));
    es.addEventListener("skip", e => {
      JSON.parse(e.data).forEach((p, k) => { hist[0][k] = p[0]; hist[1][k] = p[1]; });
    });
    es.addEventListener("tick", e => onTick(JSON.parse(e.data)));
    es.addEventListener("end", () => stop("重播"));
    es.onerror = () => { if (playing && t >= T - 1) stop("重播"); };
  }

  function stop(label) {
    if (es) es.close();
    es = null;
    playing = false;
    $("#play").textContent = label;
  }

  function onMeta(m, from) {
    meta = m;
    T = m.T;
    $("#seek").max = T - 1;
    $("#total").textContent = `/ ${T} 秒`;
    $("#desc").textContent = `${m.desc}。${m.devices.length} 台設備分成 ${new Set(m.devices.map(d => d.group)).size} 組，共用 ${info.venue_cap}M；左右兩邊跑同一份流量，只有分配做法不同。`;
    m.sides.forEach((s, k) => buildSide(sides[k], s, from));
  }

  function buildSide(el, s, from) {
    el.replaceChildren($("#side-tpl").content.cloneNode(true));
    el.querySelector(".pol").textContent = s.policy.label;
    el.querySelector(".pdesc").textContent = s.policy.desc;
    let prev = "";
    el.querySelector(".devs").innerHTML = meta.devices.map((d, i) => {
      const g = d.group !== prev;
      prev = d.group;
      return `<div class="row${g ? " gstart" : ""}" data-i="${i}">
        <span class="nm">${esc(d.name)}</span><span class="ty" title="${esc(typeOf(d.type).label)}">${esc(typeOf(d.type).label)}</span>
        <span class="chip"></span>
        <div class="track"><i class="in"></i><i class="el"></i><b class="alloc"></b><b class="dem"></b></div>
        <span class="val"></span></div>`;
    }).join("");
    el.rows = [...el.querySelectorAll(".row")].map(r => ({r, chip: r.querySelector(".chip"),
      in: r.querySelector(".in"), el: r.querySelector(".el"), alloc: r.querySelector(".alloc"),
      dem: r.querySelector(".dem"), val: r.querySelector(".val")}));
    el.log = el.querySelector(".log");
    if (from === 0) (s.prio_events || []).forEach(x => addLog(el, 0, x, false));
  }

  function addLog(el, sec, text, fresh = true) {
    const li = document.createElement("li");
    if (fresh) li.className = "new";
    li.innerHTML = `<span>${sec} 秒</span><div></div>`;
    li.lastChild.textContent = text;
    el.log.prepend(li);
    while (el.log.children.length > 60) el.log.lastChild.remove();
  }

  const pct = v => Math.max(0, Math.min(100, v / CAP * 100));

  function onTick(m) {
    t = m.t;
    $("#now").textContent = t + 1;
    $("#seek").value = t;
    m.sides.forEach((s, k) => {
      hist[k][t] = s.stats.stutter_s;
      const el = sides[k];
      if (!el.rows) return;
      const q = (key, v) => { el.querySelector(`[data-k=${key}]`).textContent = v; };
      q("stutter", s.stats.stutter_s);
      q("now", `${s.stutter_now} / ${s.stats.groups}`);
      q("used", Math.round(s.used));
      const vin = s.used_in, vel = s.used - s.used_in, cap = info.venue_cap;
      el.querySelector(".vbar .in").style.width = (vin / cap * 100) + "%";
      el.querySelector(".vbar .el").style.width = (vel / cap * 100) + "%";
      q("vin", `不可延遲 ${Math.round(vin)}M（${Math.round(vin / cap * 100)}%）`);
      q("vel", `可延遲 ${Math.round(vel)}M（${Math.round(vel / cap * 100)}%）`);
      q("vidle", `閒置 ${Math.max(0, Math.round(cap - s.used))}M`);
      s.dev.forEach((d, i) => {
        const [dem, , alloc, used, usedIn, f] = d, row = el.rows[i];
        const bad = f & 1, hi = f & 2, def = f & 4;
        row.r.classList.toggle("bad", !!bad);
        row.chip.textContent = def ? "降級" : hi ? "高" : "低";
        row.chip.className = "chip" + (def ? " def" : hi ? " hi" : "");
        row.in.style.width = pct(usedIn) + "%";
        row.el.style.left = pct(usedIn) + "%";
        row.el.style.width = (pct(used) - pct(usedIn)) + "%";
        row.alloc.style.left = pct(alloc) + "%";
        row.dem.style.left = pct(dem) + "%";
        row.val.textContent = `${Math.round(used)}/${Math.round(dem)}M`;
        row.r.title = `需求 ${dem}M，保證值 ${alloc}M，實際用量 ${used}M`;
      });
      (s.events || []).forEach(x => addLog(el, t + 1, x));
    });
    drawChart();
  }

  function drawChart() {
    const svg = $("#chart"), W = svg.clientWidth || 600, H = 180, L = 44, R = 170, TP = 10, B = 24;
    const top = Math.max(10, ...hist[0].filter(Number.isFinite), ...hist[1].filter(Number.isFinite));
    const x = s => L + s / (T - 1) * (W - L - R), y = v => TP + (1 - v / top) * (H - TP - B);
    let g = "";
    for (const v of [0, top / 2, top]) {
      g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/>` +
        `<text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${Math.round(v)}</text>`;
    }
    for (let s = 0; s < T; s += 100) g += `<text x="${x(s)}" y="${H - 6}" text-anchor="middle">${s} 秒</text>`;
    const colors = ["var(--muted)", "var(--ink)"], ends = [];
    hist.forEach((h, k) => {
      const pts = h.map((v, s) => Number.isFinite(v) ? `${x(s).toFixed(1)},${y(v).toFixed(1)}` : null).filter(Boolean);
      if (pts.length) {
        g += `<polyline points="${pts.join(" ")}" fill="none" stroke="${colors[k]}" stroke-width="${k ? 2.5 : 2}" stroke-linejoin="round"/>`;
        const last = h.length - 1;
        ends.push({k, v: h[last], yy: y(h[last]), x: x(last)});
      }
    });
    ends.sort((a, b) => a.yy - b.yy);
    if (ends.length === 2 && ends[1].yy - ends[0].yy < 16) ends[1].yy = ends[0].yy + 16;
    ends.forEach(e => {
      const name = meta ? meta.sides[e.k].policy.label : "";
      g += `<circle cx="${e.x}" cy="${y(e.v)}" r="4" fill="${colors[e.k]}"/>` +
        `<text class="lab" x="${W - R + 8}" y="${e.yy + 4}">${esc(name.split("（")[0])}：${e.v}</text>`;
    });
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.innerHTML = g;
  }

  const chartObserver = new ResizeObserver(() => drawChart());
  chartObserver.observe($("#chart"));

  function restart() { hist = [[], []]; t = 0; connect(0); }

  $("#play").addEventListener("click", () => {
    if (playing) stop("繼續");
    else if (t >= T - 1) restart();
    else connect(t + 1);
  });
  document.querySelectorAll("[data-speed]").forEach(b => b.addEventListener("click", () => {
    setSpeed(+b.dataset.speed);
    if (playing) connect(t + 1);
  }));
  ["#scenario", "#left", "#right"].forEach(s => $(s).addEventListener("change", restart));
  $("#seek").addEventListener("change", e => { t = +e.target.value; connect(t); });

  fetch("/api/info").then(r => r.json()).then(d => {
    info = d;
    fillSelects();
    setSpeed(5);
    restart();
  }).catch(() => { $("#desc").textContent = "連不到模擬伺服器：請先執行 go run ./cmd/abw-demo"; });
}
