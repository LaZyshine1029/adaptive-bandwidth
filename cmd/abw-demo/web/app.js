// 展覽館頻寬分配模擬：從 /api/stream（SSE）接收每秒的結果並畫出來。
{
  const $ = s => document.querySelector(s);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const GROUP_CAP = 100;
  const ICONS = {
    pc: '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/>',
    cam: '<rect x="2.5" y="7" width="14" height="10" rx="2"/><path d="M16.5 11l5-2.5v7l-5-2.5z"/>',
    robot: '<rect x="5" y="8" width="14" height="11" rx="2"/><circle cx="9.5" cy="13" r="1.2"/><circle cx="14.5" cy="13" r="1.2"/><path d="M12 8V4.5M10 4.5h4"/>',
    sensor: '<circle cx="12" cy="12" r="2"/><path d="M8 8a5.6 5.6 0 0 0 0 8M16 8a5.6 5.6 0 0 1 0 8M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14"/>',
    chip: '<rect x="6" y="6" width="12" height="12" rx="1.5"/><path d="M9 2.5V6M15 2.5V6M9 18v3.5M15 18v3.5M2.5 9H6M2.5 15H6M18 9h3.5M18 15h3.5"/>',
  };
  const PLAY = "M8 5v14l11-7z", PAUSE = "M7 5h3v14H7zM14 5h3v14h-3z";
  const KIND_ORDER = {short: 0, defer: 1, learn: 2, raise: 3, release: 4, ok: 5, bad: 6};

  let info, meta, es = null, t = 0, T = 600, speed = 5, playing = false, scenario = "3_all_100";
  let cum = [0, 0], groups = [];
  const sides = [$("#side0"), $("#side1")];
  const typeOf = k => info.types.find(x => x.key === k) || {short: k, icon: "pc", elastic: false};
  const icon = k => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[typeOf(k).icon] || ICONS.pc}</svg>`;
  const polName = k => (meta ? meta.sides[k].policy.plain : "");

  function setup() {
    $("#tabs").innerHTML = info.scenarios.map(s =>
      `<button role="tab" data-sc="${esc(s.key)}" aria-selected="${s.key === scenario}">${esc(s.short)}</button>`).join("");
    const opts = info.policies.map(p => `<option value="${esc(p.key)}">${esc(p.plain)}（${esc(p.label)}）</option>`).join("");
    $("#left").innerHTML = opts;
    $("#right").innerHTML = opts;
    $("#left").value = "htb";
    $("#right").value = "evolve_adm";
  }

  function setSpeed(v) {
    speed = v;
    document.querySelectorAll("[data-speed]").forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.speed === v)));
  }

  function setPlaying(on) {
    playing = on;
    $("#playicon").setAttribute("d", on ? PAUSE : PLAY);
    $("#play").setAttribute("aria-label", on ? "暫停" : "播放");
  }

  function connect(from) {
    if (es) es.close();
    const q = new URLSearchParams({scenario, left: $("#left").value, right: $("#right").value, from, speed});
    es = new EventSource("/api/stream?" + q);
    setPlaying(true);
    es.addEventListener("meta", e => onMeta(JSON.parse(e.data), from));
    es.addEventListener("skip", e => { const s = JSON.parse(e.data).at(-1); cum = [s[0], s[1]]; });
    es.addEventListener("tick", e => onTick(JSON.parse(e.data)));
    es.addEventListener("end", stop);
  }

  function stop() {
    if (es) es.close();
    es = null;
    setPlaying(false);
  }

  function onMeta(m, from) {
    meta = m;
    T = m.T;
    $("#seek").max = T - 1;
    $("#total").textContent = T;
    const spec = info.scenarios.find(s => s.key === scenario);
    $("#sdesc").textContent = `${spec.desc}。左右兩邊是同一份流量，只有分配的做法不同。`;
    const order = [];
    m.devices.forEach((d, i) => {
      let g = order.find(x => x.name === d.group);
      if (!g) order.push(g = {name: d.group, ids: []});
      g.ids.push(i);
    });
    groups = order;
    m.sides.forEach((s, k) => buildSide(sides[k], s, from));
    renderRace();
  }

  function buildSide(el, s, from) {
    el.replaceChildren($("#side-tpl").content.cloneNode(true));
    el.querySelector(".pol").textContent = s.policy.plain;
    el.querySelector(".pdesc").textContent = s.policy.desc;
    el.querySelector(".pipe").innerHTML = groups.map(g =>
      `<div class="seg" style="width:0"><i class="in"></i><i class="el"></i><span>${esc(g.name)}</span></div>`).join("");
    el.querySelector(".tiles").innerHTML = groups.map(g => `
      <button class="tile" aria-expanded="false">
        <div class="th"><b>${esc(g.name)}</b><span class="st"></span></div>
        <div class="icons">${g.ids.map(i => icon(meta.devices[i].type)).join("")}</div>
        <div class="tbar"><i class="in"></i><i class="el"></i><b></b></div>
        <div class="tnum"></div>
        <ul class="tdev">${g.ids.map(i => `<li>${icon(meta.devices[i].type)}<span>${esc(meta.devices[i].name)} ${esc(typeOf(meta.devices[i].type).short)}</span><small></small></li>`).join("")}</ul>
      </button>`).join("");
    el.querySelectorAll(".tile").forEach(b => b.addEventListener("click", () =>
      b.setAttribute("aria-expanded", String(b.getAttribute("aria-expanded") !== "true"))));
    el.ui = {
      segs: [...el.querySelectorAll(".seg")], tiles: [...el.querySelectorAll(".tile")],
      narr: el.querySelector(".narr"), log: el.querySelector(".log ol"),
      status: el.querySelector("[data-k=status]"), idle: el.querySelector("[data-k=idle]"),
    };
    if (from === 0) (s.prio_events || []).forEach(x => say(el, 0, x));
  }

  function say(el, sec, e) {
    const li = document.createElement("li");
    li.className = "k-" + e.kind;
    li.innerHTML = '<i class="dot"></i><span></span>';
    li.lastChild.textContent = e.text;
    el.ui.narr.prepend(li);
    while (el.ui.narr.children.length > 3) el.ui.narr.lastChild.remove();
    const row = document.createElement("li");
    row.innerHTML = `<span>${sec} 秒</span><div></div>`;
    row.lastChild.textContent = e.text;
    el.ui.log.prepend(row);
    while (el.ui.log.children.length > 200) el.ui.log.lastChild.remove();
  }

  const pct = (v, cap) => Math.max(0, Math.min(100, v / cap * 100));
  const fmt = v => Math.round(v);

  function groupState(s, g) {
    let need = 0, uin = 0, uel = 0, bad = false, def = false, wait = false;
    for (const i of g.ids) {
      const [d, , , u, ui, f] = s.dev[i];
      need += d; uin += ui; uel += u - ui;
      bad ||= !!(f & 1);
      def ||= !!(f & 4);
      wait ||= d - u > 1;
    }
    const st = def ? ["st-def", "降級"] : bad ? ["st-bad", "卡住"] : wait ? ["st-wait", "下載排隊"] : ["st-ok", "順暢"];
    return {need, uin, uel, bad, st};
  }

  function onTick(m) {
    t = m.t;
    $("#now").textContent = t + 1;
    $("#seek").value = t;
    const bads = [];
    m.sides.forEach((s, k) => {
      const el = sides[k];
      if (!el.ui) return;
      cum[k] = s.stats.stutter_s;
      let nbad = 0;
      groups.forEach((g, j) => {
        const gs = groupState(s, g);
        nbad += gs.bad;
        const seg = el.ui.segs[j], used = gs.uin + gs.uel;
        seg.style.width = pct(used, info.venue_cap) + "%";
        seg.children[0].style.width = used ? (gs.uin / used * 100) + "%" : "0";
        seg.children[1].style.width = used ? (gs.uel / used * 100) + "%" : "0";
        seg.children[2].style.display = used / info.venue_cap > 0.035 ? "" : "none";
        seg.classList.toggle("bad", gs.bad);
        seg.title = `${g.name}：用了 ${fmt(used)}M`;
        const tile = el.ui.tiles[j];
        tile.className = "tile t" + gs.st[0].slice(2);
        const st = tile.querySelector(".st");
        st.className = "st " + gs.st[0];
        st.textContent = gs.st[1];
        const bar = tile.querySelector(".tbar");
        bar.children[0].style.width = pct(gs.uin, GROUP_CAP) + "%";
        bar.children[1].style.width = pct(gs.uel, GROUP_CAP) + "%";
        bar.children[2].style.left = pct(gs.need, GROUP_CAP) + "%";
        tile.querySelector(".tnum").textContent = `拿到 ${fmt(gs.uin + gs.uel)} / 需要 ${fmt(gs.need)}M`;
        if (tile.getAttribute("aria-expanded") === "true") {
          tile.querySelectorAll(".tdev small").forEach((sm, n) => {
            const [d, , , u, , f] = s.dev[g.ids[n]];
            const tag = f & 4 ? "降級" : f & 2 ? "優先照顧" : "可以等";
            sm.textContent = `拿到 ${fmt(u)} / 需要 ${fmt(d)}M · ${tag}${f & 1 ? " · 卡住" : ""}`;
          });
        }
      });
      bads.push(nbad);
      el.ui.status.className = "status " + (nbad ? "bad" : "ok");
      el.ui.status.textContent = nbad ? `✕ ${nbad} 組卡住` : "✓ 全部順暢";
      el.ui.idle.textContent = `空著 ${Math.max(0, fmt(info.venue_cap - s.used))}M`;
      [...(s.events || [])].sort((a, b) => KIND_ORDER[b.kind] - KIND_ORDER[a.kind]).forEach(e => say(el, t + 1, e));
    });
    const part = (k, n) => `${esc(polName(k))}${n ? `有 <span class="n-bad">${n} 組卡住</span>` : `<span class="n-ok">全部順暢</span>`}`;
    $("#headline").innerHTML = `現在：${part(0, bads[0])}；${part(1, bads[1])}`;
    renderRace();
  }

  function renderRace() {
    if (!meta) return;
    const top = Math.max(1, ...cum);
    $("#race").innerHTML = [0, 1].map(k =>
      `<span class="rl">${esc(polName(k))}</span><span class="rb"><i style="width:${cum[k] / top * 100}%"></i></span><span class="rv">${cum[k]} 秒</span>`).join("") +
      `<span class="cap">到目前為止，各組卡住的時間加起來（越短越好）</span>`;
  }

  function restart() { cum = [0, 0]; t = 0; connect(0); }

  $("#tabs").addEventListener("click", e => {
    const b = e.target.closest("[data-sc]");
    if (!b) return;
    scenario = b.dataset.sc;
    document.querySelectorAll("[data-sc]").forEach(x => x.setAttribute("aria-selected", String(x === b)));
    restart();
  });
  $("#play").addEventListener("click", () => {
    if (playing) stop();
    else if (t >= T - 1) restart();
    else connect(t + 1);
  });
  document.querySelectorAll("[data-speed]").forEach(b => b.addEventListener("click", () => {
    setSpeed(+b.dataset.speed);
    if (playing) connect(t + 1);
  }));
  ["#left", "#right"].forEach(s => $(s).addEventListener("change", restart));
  $("#seek").addEventListener("change", e => { t = +e.target.value; connect(t); });

  fetch("/api/info").then(r => r.json()).then(d => {
    info = d;
    setup();
    setSpeed(5);
    restart();
  }).catch(() => { $("#headline").textContent = "連不到模擬伺服器：請先執行 go run ./cmd/abw-demo"; });
}
