from jinja2 import select_autoescape, Template

from conan.api.output import cli_out_write

explain_html = r"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>conan graph explain</title>
  <style>
    :root {
      --bg: #f4f6fb;
      --surface: #ffffff;
      --surface2: #f8fafc;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #64748b;
      --accent: #4f46e5;
      --accent-soft: rgba(79, 70, 229, 0.1);
      --missing: #e11d48;
      --missing-soft: #ffe4e9;
      --invalid: #7c3aed;
      --invalid-soft: #ede9fe;
      --changed: #d97706;
      --changed-soft: #fef3c7;
      --origin: #ea580c;
      --ok: #059669;
      --ok-soft: #ecfdf5;
      --idle: #94a3b8;
      --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
      --sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    [hidden] { display: none !important; }
    body { font: 13px/1.5 var(--sans); color: var(--text); background: var(--bg);
           height: 100vh; overflow: hidden; display: flex; flex-direction: column; }
    header { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; padding: 10px 16px;
             background: var(--surface); border-bottom: 1px solid var(--border); }
    header h1 { font-size: 15px; font-weight: 700; letter-spacing: -0.01em; }
    header .sub { color: var(--muted); font-size: 12px; }
    .stats { display: flex; gap: 6px; flex-wrap: wrap; }
    .stat { padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
            border: 1px solid var(--border); background: var(--surface2); }
    .stat.missing { color: var(--missing); border-color: #fecdd3; background: var(--missing-soft); }
    .stat.invalid { color: var(--invalid); border-color: #ddd6fe; background: var(--invalid-soft); }
    .stat.roots { color: var(--origin); border-color: #fed7aa; background: #fff7ed; }
    .toolbar { margin-left: auto; display: flex; gap: 8px; align-items: center; }
    input[type=search] { font: inherit; padding: 4px 10px; border: 1px solid var(--border);
                         border-radius: 8px; width: 200px; background: var(--surface2); }
    input[type=search]:focus { outline: 2px solid var(--accent-soft); border-color: var(--accent); }
    .button { font: inherit; font-size: 12px; padding: 4px 10px; border: 1px solid var(--border);
              border-radius: 8px; background: var(--surface); cursor: pointer; color: var(--text); }
    .button:hover { border-color: var(--accent); color: var(--accent); }
    .button.on { background: var(--accent); border-color: var(--accent); color: white; }
    main { flex: 1; min-height: 0; display: grid; grid-template-columns: 360px minmax(0, 1fr) 420px; }
    main.no-details { grid-template-columns: 360px minmax(0, 1fr) 0; }
    aside { overflow-y: auto; background: var(--surface); }
    #left { border-right: 1px solid var(--border); padding: 12px; }
    #details { border-left: 1px solid var(--border); padding: 14px 16px; }
    h2 { font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: var(--muted);
         margin: 6px 0 8px; font-weight: 700; }
    h3 { font-size: 11px; letter-spacing: .05em; text-transform: uppercase; color: var(--muted);
         margin: 16px 0 6px; font-weight: 700; }
    .card { border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; margin-bottom: 8px;
            background: var(--surface); cursor: pointer; transition: border-color .12s, box-shadow .12s; }
    .card:hover { border-color: #c7d2fe; }
    .card.selected { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
    .card .title { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-weight: 600; }
    .card .msg { color: #334155; margin: 6px 0; overflow-wrap: anywhere; }
    .badge { font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em;
             padding: 1px 6px; border-radius: 4px; background: var(--surface2); color: var(--muted);
             border: 1px solid var(--border); white-space: nowrap; }
    .badge.Missing, .badge.missing { color: var(--missing); background: var(--missing-soft); border-color: #fecdd3; }
    .badge.Invalid, .badge.invalid { color: var(--invalid); background: var(--invalid-soft); border-color: #ddd6fe; }
    .badge.changed { color: var(--changed); background: var(--changed-soft); border-color: #fde68a; }
    .badge.root { color: white; background: var(--origin); border-color: var(--origin); }
    .badge.ok, .badge.Cache, .badge.Download, .badge.Update, .badge.Skip, .badge.Editable, .badge.Platform {
             color: var(--ok); background: var(--ok-soft); border-color: #a7f3d0; }
    .badge.build { color: #0369a1; background: #e0f2fe; border-color: #bae6fd; }
    .ref { font-family: var(--mono); font-size: 12px; overflow-wrap: anywhere; }
    a.ref, a.link { color: var(--accent); text-decoration: none; cursor: pointer; }
    a.ref:hover, a.link:hover { text-decoration: underline; }
    .chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
    .chip { font-family: var(--mono); font-size: 11.5px; padding: 0 6px; border-radius: 4px;
            border: 1px solid var(--border); background: var(--surface2); cursor: pointer; }
    .chip.missing { border-color: #fecdd3; color: var(--missing); background: var(--missing-soft); }
    .chip:hover { border-color: var(--accent); }
    .label { color: var(--muted); font-size: 11.5px; }
    ul.hints { margin: 6px 0 0 0; list-style: none; }
    ul.hints li { position: relative; padding: 4px 8px 4px 22px; margin-top: 4px; border-radius: 6px;
                  background: #f1f5f9; font-size: 12px; overflow-wrap: anywhere; }
    ul.hints li::before { content: "\2192"; position: absolute; left: 8px; color: var(--accent); }
    .copy { margin-left: 6px; font-size: 11px; padding: 0 6px; }
    #graph-wrap { position: relative; min-width: 0; overflow: hidden; }
    svg#graph { width: 100%; height: 100%; display: block; cursor: grab;
                background-image: radial-gradient(#dbe1ea 1px, transparent 1px); background-size: 18px 18px; }
    svg#graph.dragging { cursor: grabbing; }
    .node rect.box { fill: var(--surface); stroke: var(--idle); stroke-width: 1.5; rx: 8; }
    .node text { font: 12px var(--mono); fill: var(--text); pointer-events: none; }
    .node text.sub { font: 10px var(--sans); fill: var(--muted); }
    .node { cursor: pointer; }
    .node.ok rect.box { stroke: #86d4b4; }
    .node.consumer rect.box { stroke: var(--accent); fill: #eef2ff; }
    .node.missing rect.box { stroke: var(--missing); fill: var(--missing-soft); stroke-width: 2; }
    .node.invalid rect.box { stroke: var(--invalid); fill: var(--invalid-soft); stroke-width: 2; }
    .node.changed rect.box { stroke: var(--changed); fill: var(--changed-soft); stroke-width: 2; }
    .node.origin rect.halo { fill: none; stroke: var(--origin); stroke-width: 3; stroke-dasharray: 5 3; }
    .node.build rect.box { stroke-dasharray: 4 2; }
    .node.match rect.box { stroke: var(--accent); stroke-width: 3; }
    .node.selected rect.box { stroke: var(--accent); stroke-width: 3; }
    .node .tag { font: bold 9px var(--sans); fill: white; }
    .node .tag-bg { fill: var(--origin); rx: 3; }
    path.edge { fill: none; stroke: #cbd5e1; stroke-width: 1.3; }
    path.edge.blame { stroke: var(--missing); stroke-width: 2; }
    svg.dim .node:not(.hl) { opacity: .22; }
    svg.dim path.edge:not(.hl) { opacity: .12; }
    path.edge.hl { stroke: var(--accent); stroke-width: 2.2; }
    #fit { position: absolute; right: 12px; bottom: 12px; }
    #legend { position: absolute; left: 12px; bottom: 12px; display: flex; gap: 10px; flex-wrap: wrap;
              background: rgba(255,255,255,.9); border: 1px solid var(--border); border-radius: 8px;
              padding: 4px 10px; font-size: 11.5px; color: var(--muted); }
    #legend span::before { content: ""; display: inline-block; width: 10px; height: 10px;
                           border-radius: 3px; margin-right: 4px; vertical-align: -1px;
                           border: 2px solid var(--c); background: var(--b, white); }
    table.diff { border-collapse: collapse; width: 100%; margin-top: 6px; font-size: 12px; }
    table.diff th { text-align: left; font-weight: 600; color: var(--muted); font-size: 11px;
                    padding: 2px 6px; border-bottom: 1px solid var(--border); }
    table.diff td { font-family: var(--mono); font-size: 11.5px; padding: 3px 6px;
                    border-bottom: 1px solid #f1f5f9; vertical-align: top; overflow-wrap: anywhere; }
    td.exp { color: #047857; } td.ext { color: var(--missing); }
    .cause { border-left: 3px solid var(--border); padding: 6px 0 6px 10px; margin: 8px 0; }
    .cause.local { border-left-color: var(--origin); }
    .cause.propagated { border-left-color: var(--changed); }
    .cause .msg { margin: 2px 0 4px; overflow-wrap: anywhere; }
    .crumbs { display: flex; flex-wrap: wrap; gap: 2px 4px; align-items: center; }
    .crumbs .sep { color: var(--muted); }
    .kv { display: grid; grid-template-columns: max-content 1fr; gap: 2px 10px; font-size: 12px; }
    .kv dt { color: var(--muted); } .kv dd { font-family: var(--mono); overflow-wrap: anywhere; }
    details.closest { border: 1px solid var(--border); border-radius: 8px; padding: 6px 10px; margin: 6px 0; }
    details.closest summary { cursor: pointer; font-family: var(--mono); font-size: 12px; }
    .empty { color: var(--muted); padding: 20px 4px; }
    #close-details { float: right; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>conan graph explain</h1>
      <div class="sub" id="subtitle"></div>
    </div>
    <div class="stats" id="stats"></div>
    <div class="toolbar">
      <input type="search" id="search" placeholder="Find package (Enter)">
      <button class="button" id="focus" title="Show only the nodes involved in the missing binaries">Only involved</button>
      <button class="button" id="clear">Clear selection</button>
    </div>
  </header>
  <main id="main" class="no-details">
    <aside id="left">
      <h2>Root causes</h2>
      <div id="roots"></div>
      <h2 style="margin-top:16px">Missing binaries</h2>
      <div id="missing"></div>
      <div id="remote-errors"></div>
    </aside>
    <div id="graph-wrap">
      <svg id="graph"><g id="viewport"><g id="edges"></g><g id="nodes"></g></g></svg>
      <div id="legend">
        <span style="--c: var(--missing); --b: var(--missing-soft)">missing</span>
        <span style="--c: var(--invalid); --b: var(--invalid-soft)">invalid</span>
        <span style="--c: var(--changed); --b: var(--changed-soft)">package_id changed</span>
        <span style="--c: var(--origin)">root cause</span>
        <span style="--c: #86d4b4">binary ok</span>
      </div>
      <button class="button" id="fit">Fit</button>
    </div>
    <aside id="details"></aside>
  </main>
  <script>
    const DATA = {{ data | tojson }};
    const G = DATA.graph;
    const A = DATA.analysis;
    const ENTRIES = A.nodes || {};
    const ROOTS = A.root_causes || [];
    const NODES = {};
    G.nodes.forEach(n => NODES[n.id] = n);
    const ORIGINS = {};
    ROOTS.forEach((r, i) => (ORIGINS[r.origin] = ORIGINS[r.origin] || []).push(i));
    const NODE_W = 184, NODE_H = 42, GAP_X = 26, GAP_Y = 74;
    const TYPE_LABELS = {platform: "os / arch", settings: "settings", settings_target: "settings_target",
                         options: "options", confs: "confs", python_requires: "python_requires",
                         dependency: "dependency", build_requires: "tool requires",
                         no_binaries: "no binaries", invalid: "invalid", unknown: "unknown"};
    const CHANGE_LABELS = {version: "version changed", recipe_revision: "recipe revision changed",
                           package_id: "package_id changed", added: "new dependency",
                           removed: "removed dependency", other: "changed"};

    function esc(s) {
      return String(s === undefined || s === null ? "" : s).replace(/[&<>"']/g,
        c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
    }
    function short(ref) { return ref ? String(ref).split("#")[0] : ""; }
    function status(id) {
      const e = ENTRIES[id];
      if (e && e.role !== "requested") return e.role;
      if (NODES[id] && NODES[id].consumer) return "consumer";
      return "ok";
    }
    function nodeLink(id, text) {
      return `<a class="ref" data-node="${esc(id)}">${esc(text || short(NODES[id] ? NODES[id].ref : id))}</a>`;
    }

    // ---------- Involved nodes (focus mode) ----------
    const involved = new Set();
    Object.entries(ENTRIES).forEach(([id, e]) => {
      involved.add(id);
      (e.path || []).forEach(p => involved.add(p.id));
      (e.causes || []).forEach(c => { if (c.dependency_id) involved.add(c.dependency_id); });
    });
    ROOTS.forEach(r => {
      involved.add(r.origin);
      let n = NODES[r.origin];
      // make sure the origin is reachable from the root in the focused view
      (ENTRIES[r.origin] ? ENTRIES[r.origin].path : []).forEach(p => involved.add(p.id));
    });
    // add paths to origins that are not analyzed entries, through their consumers
    ROOTS.forEach(r => {
      if (!ENTRIES[r.origin]) {
        G.nodes.forEach(n => { if (n.deps.includes(r.origin) && involved.has(n.id)) involved.add(r.origin); });
      }
    });

    let focusMode = G.nodes.length > 40;
    let selection = null;  // {kind: "node"|"root", id}

    // ---------- Layout ----------
    let positions = {};
    function visibleIds() {
      return G.nodes.filter(n => !focusMode || involved.has(n.id)).map(n => n.id);
    }
    function layout(ids) {
      const visible = new Set(ids);
      const levels = [];
      ids.forEach(id => {
        const level = NODES[id].level;
        (levels[level] = levels[level] || []).push(id);
      });
      const rows = levels.filter(Boolean);
      const parents = {};
      ids.forEach(id => NODES[id].deps.forEach(d => { if (visible.has(d)) (parents[d] = parents[d] || []).push(id); }));
      const children = {};
      ids.forEach(id => children[id] = NODES[id].deps.filter(d => visible.has(d)));
      const order = {};
      const place = () => {
        positions = {};
        const width = Math.max(...rows.filter(Boolean).map(r => r.length)) * (NODE_W + GAP_X);
        rows.forEach((row, r) => {
          if (!row) return;
          const rowWidth = row.length * (NODE_W + GAP_X) - GAP_X;
          const x0 = (width - rowWidth) / 2;
          row.forEach((id, i) => { order[id] = i; positions[id] = {x: x0 + i * (NODE_W + GAP_X), y: r * (NODE_H + GAP_Y)}; });
        });
      };
      place();
      const bary = (id, rel) => {
        const ns = rel[id] || [];
        if (!ns.length) return positions[id].x;
        return ns.reduce((s, n) => s + positions[n].x, 0) / ns.length;
      };
      for (let iter = 0; iter < 4; iter++) {
        const down = iter % 2 === 0;
        const rowIdx = rows.map((_, i) => i);
        if (down) rowIdx.reverse();
        rowIdx.forEach(r => {
          if (!rows[r]) return;
          const rel = down ? parents : children;
          const keys = {};
          rows[r].forEach(id => keys[id] = bary(id, rel));
          rows[r].sort((a, b) => keys[a] - keys[b]);
          place();
        });
      }
    }

    // ---------- Rendering ----------
    const svg = document.getElementById("graph");
    const viewport = document.getElementById("viewport");
    const SVGNS = "http://www.w3.org/2000/svg";
    function el(tag, attrs, parent) {
      const e = document.createElementNS(SVGNS, tag);
      Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, v));
      if (parent) parent.appendChild(e);
      return e;
    }
    function fitText(text, max) { return text.length > max ? text.slice(0, max - 1) + "…" : text; }
    function blameEdges() {
      const result = new Set();
      Object.entries(ENTRIES).forEach(([id, e]) => (e.causes || []).forEach(c => {
        if (c.upstream) result.add(id + ">" + c.upstream);
      }));
      return result;
    }
    const BLAME = blameEdges();

    function render() {
      const ids = visibleIds();
      layout(ids);
      const visible = new Set(ids);
      const edgesG = document.getElementById("edges");
      const nodesG = document.getElementById("nodes");
      edgesG.innerHTML = ""; nodesG.innerHTML = "";
      ids.forEach(id => {
        NODES[id].deps.forEach(d => {
          if (!visible.has(d)) return;
          const a = positions[id], b = positions[d];
          const x1 = a.x + NODE_W / 2, y1 = a.y, x2 = b.x + NODE_W / 2, y2 = b.y + NODE_H;
          const my = (y1 + y2) / 2;
          const p = el("path", {d: `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`,
                                class: "edge" + (BLAME.has(id + ">" + d) ? " blame" : "")}, edgesG);
          p.dataset.src = id; p.dataset.dst = d;
        });
      });
      ids.forEach(id => {
        const n = NODES[id];
        const st = status(id);
        const g = el("g", {class: `node ${st}` + (n.context === "build" ? " build" : "") + (ORIGINS[id] ? " origin" : ""),
                           transform: `translate(${positions[id].x},${positions[id].y})`}, nodesG);
        g.dataset.id = id;
        if (ORIGINS[id]) el("rect", {class: "halo", x: -5, y: -5, width: NODE_W + 10, height: NODE_H + 10, rx: 11}, g);
        el("rect", {class: "box", width: NODE_W, height: NODE_H}, g);
        const t = el("text", {x: 10, y: 17}, g); t.textContent = fitText(short(n.ref), 23);
        const sub = el("text", {x: 10, y: 32, class: "sub"}, g);
        const entry = ENTRIES[id];
        let subText = n.binary || (n.consumer ? "consumer" : "");
        if (st === "changed") subText = `${n.binary || ""} · package_id changed`;
        if (n.context === "build") subText += " · build";
        sub.textContent = subText;
        if (ORIGINS[id]) {
          el("rect", {class: "tag-bg", x: NODE_W - 44, y: -8, width: 40, height: 14}, g);
          const tag = el("text", {class: "tag", x: NODE_W - 40, y: 2}, g); tag.textContent = "ROOT";
        }
        const title = el("title", {}, g); title.textContent = n.ref;
        g.addEventListener("click", ev => { ev.stopPropagation(); selectNode(id, false); });
      });
      applyHighlight();
    }

    // ---------- Pan & zoom ----------
    let view = {x: 0, y: 0, k: 1};
    function applyView() { viewport.setAttribute("transform", `translate(${view.x},${view.y}) scale(${view.k})`); }
    function fit() {
      const ids = Object.keys(positions);
      if (!ids.length) return;
      const xs = ids.map(i => positions[i].x), ys = ids.map(i => positions[i].y);
      const minX = Math.min(...xs) - 20, maxX = Math.max(...xs) + NODE_W + 20;
      const minY = Math.min(...ys) - 20, maxY = Math.max(...ys) + NODE_H + 20;
      const r = svg.getBoundingClientRect();
      const k = Math.min(1.2, r.width / (maxX - minX), r.height / (maxY - minY));
      view = {k, x: (r.width - (maxX - minX) * k) / 2 - minX * k, y: (r.height - (maxY - minY) * k) / 2 - minY * k};
      applyView();
    }
    function centerOn(id) {
      const p = positions[id];
      if (!p) return;
      const r = svg.getBoundingClientRect();
      view.k = Math.max(view.k, 0.8);
      view.x = r.width / 2 - (p.x + NODE_W / 2) * view.k;
      view.y = r.height / 2 - (p.y + NODE_H / 2) * view.k;
      applyView();
    }
    svg.addEventListener("wheel", ev => {
      ev.preventDefault();
      const r = svg.getBoundingClientRect();
      const mx = ev.clientX - r.left, my = ev.clientY - r.top;
      const factor = Math.exp(-ev.deltaY * 0.0015);
      const k = Math.min(3, Math.max(0.1, view.k * factor));
      view.x = mx - (mx - view.x) * (k / view.k);
      view.y = my - (my - view.y) * (k / view.k);
      view.k = k;
      applyView();
    }, {passive: false});
    let drag = null;
    svg.addEventListener("mousedown", ev => { drag = {x: ev.clientX, y: ev.clientY, vx: view.x, vy: view.y, moved: false}; svg.classList.add("dragging"); });
    window.addEventListener("mousemove", ev => {
      if (!drag) return;
      const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      view.x = drag.vx + dx; view.y = drag.vy + dy; applyView();
    });
    window.addEventListener("mouseup", () => { drag = null; svg.classList.remove("dragging"); });
    svg.addEventListener("click", () => { if (!drag || !drag.moved) clearSelection(); });

    // ---------- Highlight ----------
    function upstreamClosure(start) {
      // nodes reached following the causes that point upstream
      const result = new Set();
      const opened = [...start];
      while (opened.length) {
        const id = opened.pop();
        if (result.has(id)) continue;
        result.add(id);
        const e = ENTRIES[id];
        if (e) (e.causes || []).forEach(c => { if (c.upstream) opened.push(c.upstream); if (c.dependency_id && c.change !== "package_id") result.add(c.dependency_id); });
      }
      return result;
    }
    function highlightSet() {
      if (!selection) return null;
      const set = new Set();
      if (selection.kind === "root") {
        const r = ROOTS[selection.id];
        set.add(r.origin);
        r.found_in.forEach(f => set.add(f.id));
        r.affects.forEach(a => set.add(a));
        // nodes between the affected ones and where the cause was found
        r.affects.forEach(a => upstreamClosure([a]).forEach(x => {
          if (ENTRIES[x]) set.add(x);
        }));
        // keep only the propagation chain: drop analyzed nodes not leading to found_in
        return set;
      }
      const id = selection.id;
      set.add(id);
      upstreamClosure([id]).forEach(x => set.add(x));
      const e = ENTRIES[id];
      if (e) (e.root_causes || []).forEach(i => set.add(ROOTS[i].origin));
      if (ORIGINS[id]) ORIGINS[id].forEach(i => ROOTS[i].affects.forEach(a => set.add(a)));
      return set;
    }
    function applyHighlight() {
      const set = highlightSet();
      svg.classList.toggle("dim", !!set);
      document.querySelectorAll("#nodes .node").forEach(g => {
        g.classList.toggle("hl", !!set && set.has(g.dataset.id));
        g.classList.toggle("selected", !!selection && selection.kind === "node" && selection.id === g.dataset.id);
      });
      document.querySelectorAll("#edges path").forEach(p => {
        p.classList.toggle("hl", !!set && set.has(p.dataset.src) && set.has(p.dataset.dst));
      });
      document.querySelectorAll("#roots .card").forEach(c => {
        c.classList.toggle("selected", !!selection && selection.kind === "root" && String(selection.id) === c.dataset.root);
      });
      document.querySelectorAll("#missing .card").forEach(c => {
        c.classList.toggle("selected", !!selection && selection.kind === "node" && selection.id === c.dataset.node);
      });
    }
    function ensureVisible(id) {
      if (focusMode && !involved.has(id)) { focusMode = false; syncFocusButton(); render(); }
    }
    function selectNode(id, center) {
      ensureVisible(id);
      selection = {kind: "node", id};
      applyHighlight();
      showDetails(id);
      if (center) centerOn(id);
    }
    function selectRoot(index) {
      selection = {kind: "root", id: index};
      ensureVisible(ROOTS[index].origin);
      applyHighlight();
      showDetails(ROOTS[index].origin);
      centerOn(ROOTS[index].origin);
    }
    function clearSelection() {
      selection = null;
      applyHighlight();
      document.getElementById("main").classList.add("no-details");
    }

    // ---------- Left panel ----------
    function hintHtml(h) {
      const m = h.match(/(--build=\S+(?: --build=\S+)*)/);
      const copy = m ? `<button class="button copy" data-copy="${esc(m[1])}">copy</button>` : "";
      return `<li>${esc(h)}${copy}</li>`;
    }
    function renderRoots() {
      const container = document.getElementById("roots");
      if (!ROOTS.length) {
        container.innerHTML = `<div class="empty">No root causes found. The closest binaries are exact matches, so the binaries may exist in a remote that is not enabled.</div>`;
        return;
      }
      container.innerHTML = ROOTS.map((r, i) => {
        const type = r.change ? CHANGE_LABELS[r.change] : (TYPE_LABELS[r.type] || r.type);
        const affects = r.affects.map(a => `<span class="chip missing" data-node="${esc(a)}">${esc(short(ENTRIES[a].ref))}</span>`).join("");
        return `<div class="card" data-root="${i}">
          <div class="title"><span class="badge root">${esc(type)}</span>${nodeLink(r.origin, short(r.ref))}</div>
          <div class="msg">${esc(r.message)}</div>
          ${affects ? `<div class="label">Causes ${r.affects.length} missing binar${r.affects.length === 1 ? "y" : "ies"}:</div><div class="chips">${affects}</div>` : ""}
          <ul class="hints">${r.hints.map(hintHtml).join("")}</ul>
        </div>`;
      }).join("");
    }
    function renderMissing() {
      const ids = A.missing || [];
      document.getElementById("missing").innerHTML = ids.map(id => {
        const e = ENTRIES[id];
        const roots = (e.root_causes || []).map(i => `<span class="chip" data-root="${i}">${esc(short(ROOTS[i].ref))}</span>`).join("");
        return `<div class="card" data-node="${esc(id)}">
          <div class="title"><span class="badge ${esc(e.role)}">${esc(e.binary)}</span><span class="ref">${esc(short(e.ref))}</span>
          ${e.context === "build" ? '<span class="badge build">build</span>' : ""}</div>
          ${roots ? `<div class="label" style="margin-top:4px">Root causes:</div><div class="chips">${roots}</div>` : ""}
        </div>`;
      }).join("") || `<div class="empty">No missing binaries</div>`;
      const errors = Object.entries(A.remote_errors || {});
      if (errors.length) {
        document.getElementById("remote-errors").innerHTML = `<h2 style="margin-top:16px">Remote errors</h2>` +
          errors.map(([r, e]) => `<div class="card"><b>${esc(r)}</b><div class="msg">${esc(e)}</div></div>`).join("");
      }
    }

    // ---------- Details ----------
    function diffTable(expected, existing) {
      const n = Math.max((expected || []).length, (existing || []).length);
      if (!n) return "";
      let rows = "";
      for (let i = 0; i < n; i++) {
        rows += `<tr><td class="exp">${esc((expected || [])[i])}</td><td class="ext">${esc((existing || [])[i])}</td></tr>`;
      }
      return `<table class="diff"><tr><th>Expected (this graph)</th><th>Existing binary</th></tr>${rows}</table>`;
    }
    function resolutionHtml(res) {
      if (!res) return "";
      const rows = (res.required_by || []).map(r => `<tr><td>${nodeLink(r.id, short(r.ref))}</td><td>${esc(r.requirement)}${r.version_range ? ' <span class="badge">range</span>' : ""}${r.force ? ' <span class="badge">force</span>' : ""}</td><td>${esc(r.resolved)}${r.overridden_from ? `<br><span class="label">overridden from ${esc(r.overridden_from)}</span>` : ""}</td></tr>`).join("");
      let html = `<table class="diff"><tr><th>Required by</th><th>Requirement</th><th>Resolved</th></tr>${rows}</table>`;
      if (res.overrides) {
        html += Object.entries(res.overrides).map(([k, v]) => `<div class="label">Override: ${esc(k)} → ${esc(v.join(", "))}</div>`).join("");
      }
      return html;
    }
    function causeHtml(c) {
      const local = !c.propagated;
      const type = c.change ? `${TYPE_LABELS[c.type]}: ${CHANGE_LABELS[c.change]}` : (TYPE_LABELS[c.type] || c.type);
      let body = `<div class="msg">${esc(c.message)}</div>`;
      if (c.type === "dependency" || c.type === "build_requires") {
        body += diffTable(c.expected ? [c.expected] : [], c.existing ? [c.existing] : []);
        if (c.dependency_id) {
          body += `<div style="margin-top:4px">${c.upstream ? "Explained upstream in " : "Dependency: "}${nodeLink(c.dependency_id)} <span class="badge ${esc(c.dependency_binary)}">${esc(c.dependency_binary)}</span></div>`;
        }
        body += resolutionHtml(c.resolution);
      } else if (c.expected) {
        body += diffTable(c.expected, c.existing);
      }
      return `<div class="cause ${local ? "local" : "propagated"}"><span class="badge ${local ? "root" : "changed"}">${esc(type)}</span>${body}</div>`;
    }
    function infoHtml(info) {
      if (!info) return "";
      let html = "";
      Object.entries(info).forEach(([section, values]) => {
        const items = Array.isArray(values) ? values : Object.entries(values).map(([k, v]) => `${k}=${v}`);
        if (!items.length) return;
        html += `<div class="label" style="margin-top:6px">[${esc(section)}]</div>` + items.map(i => `<div class="ref">${esc(i)}</div>`).join("");
      });
      return html;
    }
    function closestHtml(c, open) {
      const d = c.diff || {};
      const sections = ["platform", "settings", "settings_target", "options", "dependencies", "build_requires", "python_requires", "confs"];
      const diffs = sections.filter(s => d[s] && (d[s].expected || []).length)
        .map(s => `<div class="label" style="margin-top:6px">${esc(s)}</div>` + diffTable(d[s].expected, d[s].existing)).join("");
      return `<details class="closest"${open ? " open" : ""}><summary>${esc(c.package_id)}</summary>
        <div class="label">In: ${esc(c.remotes.join(", "))}</div>
        <div class="msg">${esc(d.explanation)}</div>${diffs}
        <details style="margin-top:6px"><summary class="label">conaninfo of this binary</summary>${infoHtml(c.info)}</details>
      </details>`;
    }
    function rootLinks(indexes) {
      return `<ul class="hints">` + indexes.map(i => `<li><a class="link" data-root="${i}">${esc(ROOTS[i].message)}</a></li>`).join("") + `</ul>`;
    }
    function showDetails(id) {
      const n = NODES[id];
      const e = ENTRIES[id];
      const st = status(id);
      let html = `<button class="button" id="close-details">Close</button>
        <div class="title" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
          <span class="badge ${esc(st === "ok" ? (n.binary || "ok") : st)}">${esc(st === "changed" ? "package_id changed" : (n.binary || st))}</span>
          ${n.context === "build" ? '<span class="badge build">build context</span>' : ""}
          ${ORIGINS[id] ? '<span class="badge root">root cause</span>' : ""}
        </div>
        <div class="ref" style="font-size:14px;font-weight:600">${esc(short(n.ref))}</div>
        <dl class="kv" style="margin-top:8px">
          <dt>reference</dt><dd>${esc(n.ref)}</dd>
          <dt>package_id</dt><dd>${esc(n.package_id)}</dd>
          ${e && e.previous_package_id ? `<dt>consumers built with</dt><dd>${esc(e.previous_package_id)}</dd>` : ""}
        </dl>`;
      if (ORIGINS[id]) {
        html += `<h3>Root causes originated here</h3>${rootLinks(ORIGINS[id])}`;
      }
      if (e) {
        html += `<h3>Path from the root</h3><div class="crumbs">` +
          e.path.map(p => nodeLink(p.id, short(p.ref))).join('<span class="sep">›</span>') + `</div>`;
        if (e.root_causes && e.root_causes.length) {
          html += `<h3>Root causes</h3>${rootLinks(e.root_causes)}`;
        }
        html += `<h3>${e.role === "changed" ? "Why did its package_id change?" : "Why is this binary missing?"}</h3>`;
        html += (e.causes || []).map(causeHtml).join("") || `<div class="msg">The closest binary is an exact match.</div>`;
        if ((e.closest_binaries || []).length) {
          const more = e.closest_binaries_total > e.closest_binaries.length ? ` (showing ${e.closest_binaries.length} of ${e.closest_binaries_total})` : "";
          html += `<h3>${e.previous_package_id ? "Binary used by the consumers" : "Closest existing binaries"}${more}</h3>` +
            e.closest_binaries.map((c, i) => closestHtml(c, i === 0)).join("");
        }
        html += `<h3>Expected binary (conaninfo)</h3>${infoHtml(e.info)}`;
      } else {
        html += `<div class="msg" style="margin-top:12px">This binary is not part of the problem.</div>`;
      }
      const consumers = G.nodes.filter(x => x.deps.includes(id));
      if (consumers.length) {
        html += `<h3>Required by</h3><div class="chips">` + consumers.map(c => `<span class="chip" data-node="${esc(c.id)}">${esc(short(c.ref))}</span>`).join("") + `</div>`;
      }
      const details = document.getElementById("details");
      details.innerHTML = html;
      details.scrollTop = 0;
      document.getElementById("main").classList.remove("no-details");
    }

    // ---------- Wiring ----------
    document.body.addEventListener("click", ev => {
      const copy = ev.target.closest("[data-copy]");
      if (copy) {
        ev.stopPropagation();
        navigator.clipboard && navigator.clipboard.writeText(copy.dataset.copy);
        copy.textContent = "copied";
        setTimeout(() => copy.textContent = "copy", 1200);
        return;
      }
      if (ev.target.id === "close-details") { clearSelection(); return; }
      const nodeEl = ev.target.closest("#left [data-node], #details [data-node]");
      if (nodeEl) { ev.stopPropagation(); selectNode(nodeEl.dataset.node, true); return; }
      const rootEl = ev.target.closest("[data-root]");
      if (rootEl) { ev.stopPropagation(); selectRoot(Number(rootEl.dataset.root)); }
    });
    function syncFocusButton() { document.getElementById("focus").classList.toggle("on", focusMode); }
    document.getElementById("focus").addEventListener("click", () => {
      focusMode = !focusMode; syncFocusButton(); render(); fit();
    });
    document.getElementById("clear").addEventListener("click", clearSelection);
    document.getElementById("fit").addEventListener("click", fit);
    const search = document.getElementById("search");
    function matches() {
      const q = search.value.trim().toLowerCase();
      return q ? G.nodes.filter(n => String(n.ref).toLowerCase().includes(q)).map(n => n.id) : [];
    }
    search.addEventListener("input", () => {
      const m = new Set(matches());
      document.querySelectorAll("#nodes .node").forEach(g => g.classList.toggle("match", m.has(g.dataset.id)));
    });
    search.addEventListener("keydown", ev => {
      if (ev.key === "Enter") { const m = matches(); if (m.length) selectNode(m[0], true); }
    });

    const missingCount = (A.missing || []).filter(id => ENTRIES[id].role === "missing").length;
    const invalidCount = (A.missing || []).filter(id => ENTRIES[id].role === "invalid").length;
    document.getElementById("subtitle").textContent = `${short(G.root_ref)} · ${G.nodes.length} nodes · Conan ${DATA.version}`;
    document.getElementById("stats").innerHTML =
      `<span class="stat missing">${missingCount} missing</span>` +
      (invalidCount ? `<span class="stat invalid">${invalidCount} invalid</span>` : "") +
      `<span class="stat roots">${ROOTS.length} root cause${ROOTS.length === 1 ? "" : "s"}</span>`;
    syncFocusButton();
    renderRoots();
    renderMissing();
    render();
    fit();
    window.addEventListener("resize", fit);
  </script>
</body>
</html>
"""


def _graph_data(deps_graph):
    ids = {n: str(i) for i, n in enumerate(deps_graph.nodes)}
    nodes = []
    for level, level_nodes in enumerate(deps_graph.by_levels()):
        for node in level_nodes:
            if node.ref is not None:
                ref = node.ref.repr_notime()
            else:
                ref = "conanfile" if node.path else "cli"
            nodes.append({"id": ids[node],
                          "ref": ref,
                          "binary": node.binary,
                          "package_id": node.package_id,
                          "context": node.context,
                          "consumer": node is deps_graph.root,
                          "level": level,
                          "deps": [ids[e.dst] for e in node.edges]})
    root = deps_graph.root
    return {"nodes": nodes,
            "root_ref": root.ref.repr_notime() if root.ref is not None else "conanfile"}


def format_explain_html(result):
    from conan import __version__
    data = {"graph": _graph_data(result["graph"]),
            "analysis": result["analysis"],
            "version": __version__}
    template = Template(explain_html, autoescape=select_autoescape(['html', 'xml']))
    cli_out_write(template.render(data=data))
