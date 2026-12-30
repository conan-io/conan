from jinja2 import select_autoescape, Template
from conan.api.output import cli_out_write
from conan.cli.formatters.html_theme import theme_context

build_order_html = r"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Conan Order Visualizer</title>
  {{ conan_head }}
  <style>
    body { height: 100vh; overflow: hidden; display: flex; flex-direction: column; }
    .dot { width: 8px; height: 8px; border-radius: 50%; flex: none; display: inline-block; }
    .dot-cache { background: var(--cn-st-cache); }
    .dot-download { background: var(--cn-st-download); }
    .dot-build { background: var(--cn-st-build); }
    .dot-missing { background: var(--cn-st-missing); }
    .header-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 14px; padding: 10px 20px;
                      background: var(--cn-surface-2); border-bottom: 1px solid var(--cn-border); flex-shrink: 0; }
    .search-wrap { position: relative; flex: 0 0 auto; }
    .search-wrap::before { content: ""; position: absolute; left: 11px; top: 50%; transform: translateY(-50%); width: 14px; height: 14px;
                           opacity: .55; background: var(--cn-muted); pointer-events: none;
                           mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='black' stroke-width='2.5'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' d='M21 21l-4.35-4.35M11 19a8 8 0 100-16 8 8 0 000 16z'/%3E%3C/svg%3E") center / contain no-repeat;
                           -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='black' stroke-width='2.5'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' d='M21 21l-4.35-4.35M11 19a8 8 0 100-16 8 8 0 000 16z'/%3E%3C/svg%3E") center / contain no-repeat; }
    .search-wrap input[type="search"] { width: 240px; max-width: 100%; padding-left: 34px; }
    .legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; color: var(--cn-muted); font-size: 12px; }
    .legend span { display: inline-flex; align-items: center; gap: 6px; }
    .legend-sep { color: var(--cn-border-strong); user-select: none; }
    .stage { position: relative; flex: 1; min-height: 0; }
    main { position: absolute; inset: 0; padding: 14px 20px 20px; overflow-x: auto; overflow-y: hidden; scroll-padding-inline: 20px; }
    main::-webkit-scrollbar { height: 12px; }
    main::-webkit-scrollbar-track { background: var(--cn-surface-2); border-top: 1px solid var(--cn-border); }
    main::-webkit-scrollbar-thumb { background: var(--cn-border-strong); background: color-mix(in srgb, var(--cn-muted) 45%, transparent);
                                    border-radius: 6px; border: 2px solid var(--cn-surface-2); }
    main::-webkit-scrollbar-thumb:hover { background: var(--cn-muted); }
    @supports not selector(::-webkit-scrollbar) { main { scrollbar-width: thin; scrollbar-color: var(--cn-border-strong) var(--cn-surface-2); } }
    .levels-track { --level-min: 280px; --level-gap: 12px; --n: 1; position: relative; height: 100%;
                    min-width: calc(var(--n) * var(--level-min) + (var(--n) - 1) * var(--level-gap)); }
    .levels { display: flex; align-items: stretch; gap: var(--level-gap); height: 100%; }
    .level { flex: 1 0 var(--level-min); min-width: var(--level-min); height: 100%; display: flex; flex-direction: column; overflow: hidden;
             background: var(--cn-surface); border: 1px solid var(--cn-border); border-radius: var(--cn-radius); box-shadow: var(--cn-shadow); }
    .level-scroll { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
    .level-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 14px; flex-shrink: 0;
                    background: var(--cn-surface-2); border-bottom: 1px solid var(--cn-border); }
    .level-label { display: flex; flex-direction: column; min-width: 0; }
    .level-name { font-size: 14px; font-weight: 700; letter-spacing: -.01em; color: var(--cn-heading); }
    .level-name span { color: var(--cn-accent); }
    .level-sub { font-size: 12px; color: var(--cn-muted); }
    .level-stats { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 5px; flex-shrink: 0; }
    .stat-chip { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px; line-height: 1.5;
                 background: var(--cn-surface); border: 1px solid var(--cn-border-strong); color: var(--cn-text-2); font: 600 11px var(--cn-mono); }
    .level-body { display: flex; flex-direction: column; gap: 6px; padding: 10px; flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; position: relative; }
    .scroll-hint { position: absolute; left: 10px; right: 10px; z-index: 50; display: none; align-items: center; justify-content: center; gap: 6px;
                   padding: 5px 10px; font-size: 12px; font-weight: 600; border-radius: 999px; cursor: pointer; user-select: none;
                   border: 1px solid var(--cn-info-line); color: var(--cn-info); background: var(--cn-surface); box-shadow: var(--cn-shadow-lg); }
    .scroll-hint.is-visible { display: flex; }
    .scroll-hint-up { top: 8px; }
    .scroll-hint-down { bottom: 8px; }
    .scroll-hint:hover { border-color: var(--cn-accent); }
    .scroll-hint .hint-icon { font-size: 14px; line-height: 1; }
    .scroll-hint .hint-label { opacity: .85; }

    .pkg { --st: var(--cn-border-strong); --wash: 0%; --wash-strong: 0%; position: relative; flex-shrink: 0; overflow: hidden; border-radius: 8px;
           background: var(--cn-surface); border: 1px solid var(--cn-border); border-left: 4px solid var(--st);
           transition: border-color .15s, box-shadow .15s, background .15s; }
    .pkg.pkg-cache { --st: var(--cn-st-cache); }
    .pkg.pkg-download { --st: var(--cn-st-download); }
    .pkg.pkg-build { --st: var(--cn-st-build); }
    .pkg.pkg-missing { --st: var(--cn-st-missing); }
    .pkg.pkg-cache, .pkg.pkg-download, .pkg.pkg-build, .pkg.pkg-missing { --wash: 20%; --wash-strong: 34%; }
    .pkg.pkg-build { --wash: 26%; --wash-strong: 40%; }
    html[data-theme="dark"] .pkg.pkg-cache, html[data-theme="dark"] .pkg.pkg-download,
    html[data-theme="dark"] .pkg.pkg-build, html[data-theme="dark"] .pkg.pkg-missing { --wash: 14%; --wash-strong: 26%; }
    .pkg:hover { border-color: var(--cn-border-strong); border-left-color: var(--st); box-shadow: var(--cn-shadow-lg); }
    .pkg.highlight { border-color: var(--cn-accent); box-shadow: 0 0 0 2px var(--cn-ring); }
    .pkg.hidden { display: none; }
    .pkg.active, .pkg.dep-linked { background: var(--cn-surface-2); border-color: var(--st); box-shadow: 0 0 0 2px var(--cn-ring); }
    .pkg.active { box-shadow: 0 0 0 3px var(--cn-ring); }
    @supports (background: color-mix(in srgb, red 10%, white)) {
      .pkg { background-image: linear-gradient(135deg, color-mix(in srgb, var(--st) var(--wash), transparent) 0%, transparent 100%); }
      .pkg.active, .pkg.dep-linked { background-image: none; background-color: color-mix(in srgb, var(--st) var(--wash-strong), var(--cn-surface-2)); }
    }
    .pkg.search-hit { box-shadow: 0 0 0 2px var(--cn-accent); }
    .pkg.open { box-shadow: var(--cn-shadow-lg); }
    .pkg.open .pkg-body { display: block; }
    .pkg-head { padding: 7px 10px 7px 8px; cursor: pointer; display: flex; align-items: center; gap: 8px; min-height: 34px; line-height: 1.3; }
    .pkg-label { flex: 1; min-width: 0; display: flex; align-items: baseline; gap: 4px; overflow: hidden; white-space: nowrap; font-family: var(--cn-mono); }
    .pkg-name { font-weight: 650; font-size: 13px; flex-shrink: 0; max-width: 55%; overflow: hidden; text-overflow: ellipsis; }
    .pkg-version { color: var(--cn-muted); font-size: 12px; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
    .pkg-version::before { content: "/"; margin-right: 2px; }
    .pkg-tags { display: flex; flex-shrink: 0; gap: 4px; align-items: center; }
    .tag { font: 600 11px/1.4 var(--cn-mono); padding: 1px 7px; border-radius: 999px; white-space: nowrap; border: 1px solid transparent; }
    .tag-deps-down { background: var(--cn-info-bg); color: var(--cn-info); border-color: var(--cn-info-line); }
    .tag-deps-up { background: var(--cn-warn-bg); color: var(--cn-warn); border-color: var(--cn-warn-line); }
    .tag-context { background: var(--cn-surface-2); color: var(--cn-muted); border-color: var(--cn-border-strong); }
    .tag-context.tag-context-build { background: var(--cn-warn-bg); color: var(--cn-warn); border-color: var(--cn-warn-line); }
    .legend .tag { pointer-events: none; }
    .legend-line { width: 22px; height: 2px; flex: none; border-radius: 1px; background: var(--cn-accent); }
    .toolbar-end { margin-left: auto; display: flex; align-items: center; flex-wrap: wrap; gap: 8px 18px; }
    .toolbar-switch { gap: 8px; font-size: 13px; color: var(--cn-text-2); }
    .level-nav { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; color: var(--cn-text-2); white-space: nowrap; }
    .level-nav[hidden] { display: none; }
    .level-nav .cn-btn { min-width: 30px; padding-left: 0; padding-right: 0; justify-content: center; }
    .level-nav .cn-btn:disabled { opacity: .4; cursor: default; pointer-events: none; }
    .links { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; z-index: 10; }
    .link { fill: none; stroke-linecap: round; }
    .link-dim { stroke: var(--cn-muted); stroke-width: 1; stroke-opacity: .4; }
    .link-halo { stroke: var(--cn-surface); stroke-width: 5; stroke-opacity: .75; }
    .link-hot { stroke: var(--cn-accent); stroke-width: 2; }
    .pkg-body { display: none; border-top: 1px solid var(--cn-border); padding: 12px; font-size: 13px; background: var(--cn-surface-2); max-height: 340px; overflow-y: auto; }
    .section { margin-bottom: 10px; }
    .section:last-child { margin-bottom: 0; }
    .section-title { font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--cn-muted); margin-bottom: 6px; }
    .section-title.down, .section-title.up { color: var(--cn-text-2); }
    .details-heading { font-size: 13px; font-weight: 700; color: var(--cn-heading); margin-bottom: 8px; }
    .rel-section:not(:empty) + .details-section { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--cn-border); }
    .rel-list { list-style: none; margin: 0; padding: 0; }
    .rel-list li { font: 12px/1.4 var(--cn-mono); padding: 5px 8px; margin-bottom: 4px; border-radius: 6px; cursor: pointer; word-break: break-word;
                   background: var(--cn-surface); border: 1px solid var(--cn-border); transition: border-color .15s, color .15s; }
    .rel-list li:hover { border-color: var(--cn-accent); color: var(--cn-accent); }
    .rel-list li .lvl { margin-left: 4px; color: var(--cn-muted); font-size: 11px; }
    .rel-empty { font-size: 12px; color: var(--cn-muted); font-style: italic; }
    .kv-grid { display: flex; flex-wrap: wrap; gap: 5px 6px; }
    .kv { display: inline-flex; align-items: baseline; gap: 5px; padding: 2px 9px; border-radius: 999px; max-width: 100%;
          background: var(--cn-surface); border: 1px solid var(--cn-border-strong); }
    .kv-key { color: var(--cn-muted); font-size: 11px; white-space: nowrap; }
    .kv-key::after { content: ":"; }
    .kv-val { font: 11px var(--cn-mono); word-break: break-word; color: var(--cn-text); }
    .opt-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 12px; overflow: hidden;
                 background: var(--cn-surface); border: 1px solid var(--cn-border); border-radius: 6px; }
    .opt-table th, .opt-table td { padding: 5px 9px; border-bottom: 1px solid var(--cn-border); text-align: left; vertical-align: top; }
    .opt-table th { background: var(--cn-surface-2); color: var(--cn-muted); font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; }
    .opt-table td.opt-key { color: var(--cn-muted); width: 42%; word-break: break-word; border-right: 1px solid var(--cn-border); }
    .opt-table td.opt-val { font-family: var(--cn-mono); word-break: break-word; }
    .opt-table tr:last-child td { border-bottom: none; }
    .depends-list { list-style: none; margin: 0; padding: 0; }
    .depends-list li { font: 12px/1.4 var(--cn-mono); padding: 2px 0; color: var(--cn-accent); word-break: break-all; }
    .depends-list li::before { content: "\2192 "; color: var(--cn-muted); }
    .hash { display: none; }
    .empty-msg { text-align: center; padding: 48px; color: var(--cn-muted); font-weight: 500; }
    @media (max-width: 640px) {
      .header-toolbar, main { padding-left: 10px; padding-right: 10px; }
    }
  </style>
</head>
<body>
  <header class="cn-header">
    {{ conan_brand }}
    <span class="cn-sep"></span>
    <h2 class="cn-title">Build order</h2>
    <div class="cn-header-meta" id="meta-bar"></div>
    {{ conan_theme_toggle }}
  </header>
  <div class="header-toolbar">
    <div class="search-wrap">
      <input type="search" class="cn-input" id="search" placeholder="Search packages...">
    </div>
    <div class="legend">
      <span><span class="dot dot-cache"></span> Cache</span>
      <span><span class="dot dot-download"></span> Download</span>
      <span><span class="dot dot-missing"></span> Missing</span>
      <span><span class="dot dot-build"></span> Build</span>
      <span class="legend-sep">|</span>
      <span><span class="tag tag-deps-down">&darr;</span> Depends on</span>
      <span><span class="tag tag-deps-up">&uarr;</span> Depended on by</span>
      <span class="legend-sep">|</span>
      <span><span class="legend-line"></span> Line to a dependency</span>
    </div>
    <div class="toolbar-end">
      <div class="level-nav" id="level-nav" hidden>
        <button type="button" class="cn-btn cn-btn--sm" id="levels-prev" title="Scroll towards the first level" aria-label="Scroll towards the first level">&larr;</button>
        <span id="level-nav-label"></span>
        <button type="button" class="cn-btn cn-btn--sm" id="levels-next" title="Scroll towards the last level" aria-label="Scroll towards the last level">&rarr;</button>
      </div>
      <label class="cn-switch toolbar-switch" title="Draw a line from every package to each package it depends on. Without it, only the lines of the selected package are drawn.">
        <input type="checkbox" id="all-links">
        All lines
      </label>
    </div>
  </div>

  <div class="stage">
    <main id="scroller">
      <div class="levels-track" id="track">
        <div class="levels" id="levels"></div>
        <svg class="links" id="links" aria-hidden="true"><g id="link-paths"></g></svg>
      </div>
      <div class="empty-msg" id="empty" style="display:none">No packages match the filter.</div>
    </main>
  </div>

  <script>
    const BUILD_ORDER = {{ build_order | tojson }};

    /*
     * Adapt Conan build-order JSON to the UI package-card model.
     *
     * Build-order JSON is always:
     *   { order_by, reduced, profiles, order: [ ... ] }
     * where order_by is "recipe" or "configuration".
     *
     * "Normalized" data is the same wrapper with order flattened to
     *   [ [packageCard, ...], ... ]
     * where each packageCard has a unique pref, and depends points to other
     * prefs (so the UI can index and link packages the same way for both
     * --order-by modes).
     */

    /** Build a package reference string (ref:package_id[#prev]). */
    function makePref(ref, packageId, prev) {
      let pref = `${ref}:${packageId}`;
      if (prev) pref += `#${prev}`;
      return pref;
    }

    /**
     * Expand one recipe level into flat package cards.
     * Recipe depends are kept temporarily as _recipe_depends for later
     * resolution into pref-based depends.
     */
    function flattenRecipeLevel(level) {
      const flat = [];
      for (const item of level) {
        const ref = item.ref;
        const recipeDepends = item.depends || [];
        for (const packageLevel of item.packages) {
          for (const pkg of packageLevel) {
            flat.push({
              ref,
              pref: makePref(ref, pkg.package_id, pkg.prev),
              package_id: pkg.package_id,
              prev: pkg.prev ?? null,
              context: pkg.context,
              binary: pkg.binary,
              options: pkg.options || [],
              filenames: pkg.filenames || [],
              depends: [...(pkg.depends || [])],
              overrides: pkg.overrides || {},
              build_args: pkg.build_args ?? null,
              info: pkg.info || {},
              _recipe_depends: [...recipeDepends],
            });
          }
        }
      }
      return flat;
    }

    /**
     * Turn recipe-level depends (recipe refs) into package-level depends (prefs).
     * Mutates the flattened levels in place.
     */
    function resolveRecipeDepends(normalizedOrder) {
      const refToPrefs = new Map();
      for (const level of normalizedOrder) {
        for (const pkg of level) {
          if (pkg.ref && pkg.pref) {
            if (!refToPrefs.has(pkg.ref)) refToPrefs.set(pkg.ref, []);
            refToPrefs.get(pkg.ref).push(pkg.pref);
          }
        }
      }

      for (const level of normalizedOrder) {
        for (const pkg of level) {
          if (pkg._recipe_depends) {
            const deps = [];
            for (const depRef of pkg._recipe_depends) {
              deps.push(...(refToPrefs.get(depRef) || []));
            }
            pkg.depends = deps;
            delete pkg._recipe_depends;
          }
        }
      }
    }

    /**
     * Convert build-order JSON into the UI package-card model.
     * Returns { order_by, reduced, profiles, order } with flat package cards
     * keyed by pref, for both recipe and configuration order_by.
     */
    function normalizeOrderData(data) {
      const orderBy = data.order_by;
      const order = data.order || [];
      let normalizedOrder;

      if (orderBy === "recipe") {
        normalizedOrder = order.map(flattenRecipeLevel);
        resolveRecipeDepends(normalizedOrder);
      } else {
        // configuration: already flat package cards with pref
        normalizedOrder = order;
      }

      return {
        order_by: orderBy,
        reduced: data.reduced ?? false,
        order: normalizedOrder,
        profiles: data.profiles || {},
      };
    }

    function orderLevels(data) {
      const known = new Set();
      data.order.forEach(level => level.forEach(pkg => known.add(pkg.pref)));
      const links = new Map();
      const addLink = pref => links.set(pref, (links.get(pref) || 0) + 1);
      data.order.forEach(level => level.forEach(pkg => pkg.depends.filter(dep => known.has(dep)).forEach(dep => {
        addLink(pkg.pref);
        addLink(dep);
      })));
      const count = pkg => links.get(pkg.pref) || 0;
      data.order.forEach(level => level.sort((a, b) => count(b) - count(a) || a.ref.localeCompare(b.ref) || a.pref.localeCompare(b.pref)));
    }

    const ORDER_DATA = normalizeOrderData(BUILD_ORDER);
    orderLevels(ORDER_DATA);

    function parseRef(ref) {
      const m = ref.match(/^([^/]+)\/([^#]+)/);
      return m ? { name: m[1], version: m[2] } : { name: ref, version: "" };
    }

    function binaryClass(binary) {
      const map = { Cache: "pkg-cache", Download: "pkg-download", Missing: "pkg-missing", Build: "pkg-build", EditableBuild: "pkg-build" };
      return map[binary] || "pkg-other";
    }

    function renderKV(obj) {
      if (!obj || typeof obj !== "object" || Object.keys(obj).length === 0) return "";
      return `<div class="kv-grid">${Object.entries(obj).map(([k, v]) =>
        `<div class="kv"><span class="kv-key">${escapeHtml(k)}</span><span class="kv-val">${escapeHtml(String(v ?? "null"))}</span></div>`
      ).join("")}</div>`;
    }

    function renderOptionsTable(obj) {
      if (!obj || typeof obj !== "object" || Object.keys(obj).length === 0) return "";
      const rows = Object.entries(obj).map(([k, v]) =>
        `<tr><td class="opt-key">${escapeHtml(k)}</td><td class="opt-val">${escapeHtml(String(v ?? "null"))}</td></tr>`
      ).join("");
      return `<table class="opt-table"><thead><tr><th>Option</th><th>Value</th></tr></thead><tbody>${rows}</tbody></table>`;
    }

    function renderList(title, items) {
      if (!items || items.length === 0) return "";
      const lis = items.map(i => `<li>${escapeHtml(i)}</li>`).join("");
      return `<div class="section"><div class="section-title">${title}</div><ul class="depends-list">${lis}</ul></div>`;
    }

    function escapeHtml(s) {
      return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
    }

    function countByBinary(order) {
      const counts = { Cache: 0, Download: 0, Missing: 0, Build: 0, Other: 0 };
      order.forEach(level => level.forEach(pkg => {
        if (pkg.binary === "EditableBuild") counts.Build++;
        else if (counts[pkg.binary] !== undefined) counts[pkg.binary]++;
        else counts.Other++;
      }));
      return counts;
    }

    function renderMeta(data) {
      const total = data.order.reduce((s, l) => s + l.length, 0);
      const counts = countByBinary(data.order);
      const bar = document.getElementById("meta-bar");
      bar.innerHTML = [
        `<span class="cn-pill cn-pill--accent"><b>${total}</b> packages</span>`,
        `<span class="cn-pill cn-pill--accent"><b>${data.order.length}</b> levels</span>`,
        `<span class="cn-pill"><span class="dot dot-cache"></span><b>${counts.Cache}</b> Cache</span>`,
        `<span class="cn-pill"><span class="dot dot-download"></span><b>${counts.Download}</b> Download</span>`,
        `<span class="cn-pill"><span class="dot dot-missing"></span><b>${counts.Missing}</b> Missing</span>`,
        counts.Build ? `<span class="cn-pill"><span class="dot dot-build"></span><b>${counts.Build}</b> Build</span>` : "",
        `<span class="cn-pill">order_by <b>${escapeHtml(data.order_by)}</b></span>`,
        `<span class="cn-pill">reduced <b>${data.reduced}</b></span>`,
      ].join("");
    }

    const PACKAGE_INDEX = new Map();
    const DEPENDENTS_INDEX = new Map();

    function buildIndexes(data) {
      PACKAGE_INDEX.clear();
      DEPENDENTS_INDEX.clear();

      data.order.forEach((level, levelIdx) => {
        level.forEach((pkg, pkgIdx) => {
          PACKAGE_INDEX.set(pkg.pref, { pkg, levelIdx, pkgIdx, id: `pkg-${levelIdx}-${pkgIdx}` });
        });
      });

      PACKAGE_INDEX.forEach(entry => {
        entry.pkg.depends.forEach(depPref => {
          if (!DEPENDENTS_INDEX.has(depPref)) DEPENDENTS_INDEX.set(depPref, []);
          DEPENDENTS_INDEX.get(depPref).push(entry);
        });
      });
    }

    function getRelations(pref) {
      const entry = PACKAGE_INDEX.get(pref);
      if (!entry) return { deps: [], dependents: [] };
      const deps = entry.pkg.depends
        .map(d => PACKAGE_INDEX.get(d))
        .filter(Boolean)
        .sort((a, b) => a.levelIdx - b.levelIdx || parseRef(a.pkg.ref).name.localeCompare(parseRef(b.pkg.ref).name));
      const dependents = (DEPENDENTS_INDEX.get(pref) || [])
        .slice()
        .sort((a, b) => a.levelIdx - b.levelIdx || parseRef(a.pkg.ref).name.localeCompare(parseRef(b.pkg.ref).name));
      return { deps, dependents };
    }

    function renderRelItem(entry) {
      const { name, version } = parseRef(entry.pkg.ref);
      const label = version ? `${name}/${version}` : name;
      return `<li data-target="${entry.id}" title="Go to ${escapeHtml(label)}">${escapeHtml(label)}<span class="lvl">L${entry.levelIdx}</span></li>`;
    }

    function renderRelations(pref) {
      const { deps, dependents } = getRelations(pref);
      const parts = [];

      if (deps.length) {
        parts.push(`
          <div class="section">
            <div class="section-title down">Depends on (${deps.length})</div>
            <ul class="rel-list rel-down">${deps.map(renderRelItem).join("")}</ul>
          </div>`);
      }

      if (dependents.length) {
        parts.push(`
          <div class="section">
            <div class="section-title up">Depended on by (${dependents.length})</div>
            <ul class="rel-list rel-up">${dependents.map(renderRelItem).join("")}</ul>
          </div>`);
      }

      return parts.join("");
    }

    function renderDetails(pkg, info) {
      const parts = [];

      if (pkg.context) {
        parts.push(`<div class="section"><div class="section-title">Context</div>${renderKV({ context: pkg.context })}</div>`);
      }

      parts.push(`
        <div class="section"><div class="section-title">Ref</div>
          <div class="kv-grid">
            <div class="kv"><span class="kv-val">${escapeHtml(pkg.ref)}</span></div>
            <div class="kv"><span class="kv-key">package_id</span><span class="kv-val">${escapeHtml(pkg.package_id || "")}</span></div>
          </div>
        </div>`);

      if (info.settings) {
        parts.push(`<div class="section"><div class="section-title">Settings</div>${renderKV(info.settings)}</div>`);
      }
      if (info.options) {
        parts.push(`<div class="section"><div class="section-title">Options</div>${renderOptionsTable(info.options)}</div>`);
      }
      if (info.requires) {
        parts.push(renderList("Requires", info.requires));
      }
      if (pkg.build_args) {
        parts.push(`<div class="section"><div class="section-title">Build args</div><div class="kv-grid"><div class="kv"><span class="kv-val">${escapeHtml(pkg.build_args)}</span></div></div></div>`);
      }
      if (pkg.filenames && pkg.filenames.length) {
        parts.push(renderList("Sources", pkg.filenames));
      }
      if (pkg.options && pkg.options.length) {
        parts.push(renderList("Override", pkg.options));
      }
      if (info.compatibility_delta) {
        parts.push(`<div class="section"><div class="section-title">Compatibility</div>${renderKV({ settings: JSON.stringify(info.compatibility_delta.settings) })}</div>`);
      }

      return `<div class="details-section"><div class="details-heading">Details</div>${parts.join("")}</div>`;
    }

    function clearHighlightClasses() {
      document.querySelectorAll(".pkg").forEach(p => {
        p.classList.remove("active", "dep-linked");
      });
    }

    function clearHighlights() {
      clearHighlightClasses();
      updateScrollHints();
      scheduleLinks();
    }

    function getLinkedPackages(body) {
      return [...body.querySelectorAll(".pkg.active, .pkg.dep-linked, .pkg.search-hit")]
        .filter(p => !p.classList.contains("hidden"));
    }

    function isLinkedAbove(body, el) {
      const bodyRect = body.getBoundingClientRect();
      const elRect = el.getBoundingClientRect();
      return elRect.bottom < bodyRect.top + 6 || elRect.top < bodyRect.top + 6;
    }

    function isLinkedBelow(body, el) {
      const bodyRect = body.getBoundingClientRect();
      const elRect = el.getBoundingClientRect();
      return elRect.top > bodyRect.bottom - 6 || elRect.bottom > bodyRect.bottom - 6;
    }

    function setHintState(hint, visible, count, label) {
      hint.classList.toggle("is-visible", visible);
      hint.querySelector(".hint-count").textContent = visible ? String(count) : "";
      hint.querySelector(".hint-label").textContent = visible ? label : "";
    }

    function updateScrollHints() {
      document.querySelectorAll(".level").forEach(level => {
        const body = level.querySelector(".level-body");
        const hintUp = level.querySelector(".scroll-hint-up");
        const hintDown = level.querySelector(".scroll-hint-down");
        if (!body || !hintUp || !hintDown) return;

        const linked = getLinkedPackages(body);
        if (!linked.length) {
          setHintState(hintUp, false, 0, "");
          setHintState(hintDown, false, 0, "");
          return;
        }

        const above = linked.filter(pkg => isLinkedAbove(body, pkg));
        const below = linked.filter(pkg => isLinkedBelow(body, pkg));

        setHintState(hintUp, above.length > 0, above.length, "above");
        setHintState(hintDown, below.length > 0, below.length, "below");
      });
    }

    function scrollToLinked(body, direction) {
      const linked = getLinkedPackages(body);
      let target = null;

      if (direction === "up") {
        target = linked
          .filter(pkg => isLinkedAbove(body, pkg))
          .sort((a, b) => b.getBoundingClientRect().top - a.getBoundingClientRect().top)[0];
      } else {
        target = linked
          .filter(pkg => isLinkedBelow(body, pkg))
          .sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top)[0];
      }

      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "nearest" });
        setTimeout(updateScrollHints, 400);
      }
    }

    function highlightRelations(pref) {
      clearHighlightClasses();
      const { deps, dependents } = getRelations(pref);
      const self = PACKAGE_INDEX.get(pref);
      if (self) document.getElementById(self.id)?.classList.add("active");
      deps.forEach(e => document.getElementById(e.id)?.classList.add("dep-linked"));
      dependents.forEach(e => document.getElementById(e.id)?.classList.add("dep-linked"));
      requestAnimationFrame(() => {
        updateScrollHints();
        setTimeout(updateScrollHints, 100);
      });
      scheduleLinks();
    }

    let navFrame = 0;

    function scheduleLevelNav() {
      if (!navFrame) navFrame = requestAnimationFrame(updateLevelNav);
    }

    function updateLevelNav() {
      navFrame = 0;
      const scroller = document.getElementById("scroller");
      const nav = document.getElementById("level-nav");
      const maxScroll = scroller.scrollWidth - scroller.clientWidth;
      nav.hidden = maxScroll <= 1;
      if (nav.hidden) return;

      const view = scroller.getBoundingClientRect();
      const visible = [];
      document.querySelectorAll(".level").forEach((level, i) => {
        const r = level.getBoundingClientRect();
        if (r.left >= view.left - r.width / 2 && r.right <= view.right + r.width / 2) visible.push(i);
      });
      const total = document.querySelectorAll(".level").length;
      const first = visible[0];
      const last = visible[visible.length - 1];
      document.getElementById("level-nav-label").textContent =
        first === last ? `Level ${first} of ${total}` : `Levels ${first}-${last} of ${total}`;
      document.getElementById("levels-prev").disabled = scroller.scrollLeft <= 1;
      document.getElementById("levels-next").disabled = scroller.scrollLeft >= maxScroll - 1;
    }

    function scrollLevels(direction) {
      const scroller = document.getElementById("scroller");
      const levels = document.querySelectorAll(".level");
      const step = levels.length > 1
        ? levels[1].getBoundingClientRect().left - levels[0].getBoundingClientRect().left
        : levels[0].getBoundingClientRect().width;
      const perPage = Math.max(1, Math.floor(scroller.clientWidth / step) - 1);
      scroller.scrollBy({ left: direction * perPage * step, behavior: "smooth" });
    }

    let linkFrame = 0;

    function scheduleLinks() {
      if (!linkFrame) linkFrame = requestAnimationFrame(drawLinks);
    }

    function cardAnchor(entry, origin, bodyRects) {
      if (!entry.el) {
        entry.el = document.getElementById(entry.id);
        entry.head = entry.el.querySelector(".pkg-head");
        entry.scroller = entry.el.closest(".level-body");
      }
      if (!entry.el.offsetParent) return null;
      let body = bodyRects.get(entry.scroller);
      if (!body) {
        body = entry.scroller.getBoundingClientRect();
        bodyRects.set(entry.scroller, body);
      }
      const head = entry.head.getBoundingClientRect();
      const top = Math.max(head.top, body.top);
      const bottom = Math.min(head.bottom, body.bottom);
      if (bottom <= top) return null;
      const card = entry.el.getBoundingClientRect();
      return { left: card.left - origin.left, right: card.right - origin.left, y: (top + bottom) / 2 - origin.top };
    }

    function linkPath(from, to) {
      let x1, x2;
      if (to.right <= from.left + 1) {
        x1 = from.left;
        x2 = to.right;
      } else if (to.left >= from.right - 1) {
        x1 = from.right;
        x2 = to.left;
      } else {
        return "";
      }
      const mid = ((x1 + x2) / 2).toFixed(1);
      const y1 = from.y.toFixed(1);
      const y2 = to.y.toFixed(1);
      return `M${x1.toFixed(1)} ${y1}C${mid} ${y1} ${mid} ${y2} ${x2.toFixed(1)} ${y2}`;
    }

    function drawLinks() {
      linkFrame = 0;
      const layer = document.getElementById("link-paths");
      const showAll = document.getElementById("all-links").checked;
      const activeEl = document.querySelector(".pkg.active");
      const activePref = activeEl ? activeEl.dataset.pref : null;
      if (!showAll && !activePref) {
        layer.textContent = "";
        return;
      }

      const origin = document.getElementById("links").getBoundingClientRect();
      const bodyRects = new Map();
      const anchors = new Map();
      const anchorOf = entry => {
        if (!anchors.has(entry)) anchors.set(entry, cardAnchor(entry, origin, bodyRects));
        return anchors.get(entry);
      };
      const addEdge = (paths, from, to) => {
        const a = anchorOf(from);
        const b = anchorOf(to);
        const d = a && b ? linkPath(a, b) : "";
        if (d) paths.push(d);
      };

      const dim = [];
      const hot = [];
      if (showAll) {
        PACKAGE_INDEX.forEach(from => from.pkg.depends.forEach(depPref => {
          const to = PACKAGE_INDEX.get(depPref);
          if (to && from.pkg.pref !== activePref && depPref !== activePref) addEdge(dim, from, to);
        }));
      }
      const self = PACKAGE_INDEX.get(activePref);
      if (self) {
        const { deps, dependents } = getRelations(activePref);
        deps.forEach(to => addEdge(hot, self, to));
        dependents.forEach(from => addEdge(hot, from, self));
      }

      layer.innerHTML =
        dim.map(d => `<path class="link link-dim" d="${d}"/>`).join("") +
        hot.map(d => `<path class="link link-halo" d="${d}"/>`).join("") +
        hot.map(d => `<path class="link link-hot" d="${d}"/>`).join("");
    }

    function focusPackage(id) {
      const el = document.getElementById(id);
      if (!el) return;
      document.querySelectorAll(".pkg.open").forEach(p => {
        if (p !== el) p.classList.remove("open");
      });
      el.classList.add("open");
      const rel = el.querySelector(".rel-section");
      if (rel) rel.innerHTML = renderRelations(el.dataset.pref);
      highlightRelations(el.dataset.pref);
      el.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
      setTimeout(updateScrollHints, 350);
    }

    function renderPackage(pkg, levelIdx, pkgIdx) {
      const { name, version } = parseRef(pkg.ref);
      const id = `pkg-${levelIdx}-${pkgIdx}`;
      const info = pkg.info || {};
      const { deps, dependents } = getRelations(pkg.pref);
      const contextClass = pkg.context === "build" ? " tag-context-build" : "";

      return `
        <article class="pkg ${binaryClass(pkg.binary)}" id="${id}" data-pref="${escapeHtml(pkg.pref)}" data-ref="${escapeHtml(pkg.ref)}" data-binary="${escapeHtml(pkg.binary)}" data-search="${escapeHtml([pkg.ref, pkg.pref, pkg.package_id, pkg.prev, pkg.context, name].filter(Boolean).join(" ").toLowerCase())}">
          <div class="pkg-head" title="${escapeHtml(pkg.ref)} &bull; ${escapeHtml(pkg.binary)}${pkg.context ? ` &bull; ${escapeHtml(pkg.context)}` : ""}">
            <span class="pkg-label">
              <span class="pkg-name">${escapeHtml(name)}</span>
              <span class="pkg-version">${escapeHtml(version)}</span>
            </span>
            <span class="pkg-tags">
              ${pkg.context ? `<span class="tag tag-context${contextClass}" title="Context">${escapeHtml(pkg.context)}</span>` : ""}
              ${deps.length ? `<span class="tag tag-deps-down" title="Depends on">&darr;${deps.length}</span>` : ""}
              ${dependents.length ? `<span class="tag tag-deps-up" title="Depended on by">&uarr;${dependents.length}</span>` : ""}
            </span>
          </div>
          <div class="pkg-body">
            <div class="rel-section"></div>
            ${renderDetails(pkg, info)}
          </div>
        </article>`;
    }

    function renderLevels(data) {
      const container = document.getElementById("levels");
      document.getElementById("track").style.setProperty("--n", data.order.length);
      container.innerHTML = data.order.map((level, i) => {
        const cache = level.filter(p => p.binary === "Cache").length;
        const download = level.filter(p => p.binary === "Download").length;
        const missing = level.filter(p => p.binary === "Missing").length;
        const build = level.filter(p => p.binary === "Build" || p.binary === "EditableBuild").length;
        const pkgs = level.map((p, j) => renderPackage(p, i, j)).join("");
        const pkgLabel = level.length === 1 ? "package" : "packages";
        return `
          <section class="level" data-level="${i}">
            <div class="level-header" title="Level ${i}">
              <div class="level-label">
                <div class="level-name">Level <span>${i}</span></div>
                <div class="level-sub">${level.length} ${pkgLabel}</div>
              </div>
              <div class="level-stats">
                ${cache ? `<span class="stat-chip"><span class="dot dot-cache"></span>${cache}</span>` : ""}
                ${download ? `<span class="stat-chip"><span class="dot dot-download"></span>${download}</span>` : ""}
                ${missing ? `<span class="stat-chip"><span class="dot dot-missing"></span>${missing}</span>` : ""}
                ${build ? `<span class="stat-chip"><span class="dot dot-build"></span>${build}</span>` : ""}
              </div>
            </div>
            <div class="level-scroll">
              <div class="level-body">${pkgs}</div>
              <button type="button" class="scroll-hint scroll-hint-up" title="Related items above">
                <span class="hint-icon">&#9650;</span>
                <span class="hint-count"></span>
                <span class="hint-label"></span>
              </button>
              <button type="button" class="scroll-hint scroll-hint-down" title="Related items below">
                <span class="hint-icon">&#9660;</span>
                <span class="hint-count"></span>
                <span class="hint-label"></span>
              </button>
            </div>
          </section>`;
      }).join("");
    }

    function applyFilters() {
      const q = document.getElementById("search").value.trim().toLowerCase();
      let visible = 0;

      document.querySelectorAll(".pkg").forEach(el => {
        const matchSearch = !q || el.dataset.search.includes(q);
        el.classList.remove("hidden");
        el.classList.toggle("search-hit", !!q && matchSearch);
        if (matchSearch) visible++;
      });

      document.querySelectorAll(".level").forEach(level => {
        level.style.display = "";
      });

      document.getElementById("empty").style.display = q && visible === 0 ? "" : "none";
    }

    function bindEvents() {
      document.getElementById("search").addEventListener("input", () => {
        applyFilters();
        updateScrollHints();
        scheduleLinks();
      });

      document.getElementById("all-links").addEventListener("change", scheduleLinks);

      document.getElementById("levels").addEventListener("click", e => {
        const hint = e.target.closest(".scroll-hint");
        if (hint) {
          e.stopPropagation();
          const level = hint.closest(".level");
          const body = level?.querySelector(".level-body");
          if (body) scrollToLinked(body, hint.classList.contains("scroll-hint-up") ? "up" : "down");
          return;
        }

        const relItem = e.target.closest(".rel-list li[data-target]");
        if (relItem) {
          e.stopPropagation();
          focusPackage(relItem.dataset.target);
          return;
        }

        const pkgHead = e.target.closest(".pkg-head");
        if (!pkgHead) return;

        const pkgEl = pkgHead.closest(".pkg");
        const wasOpen = pkgEl.classList.contains("open");
        document.querySelectorAll(".pkg.open").forEach(p => p.classList.remove("open"));
        clearHighlights();

        if (!wasOpen) {
          pkgEl.classList.add("open");
          const rel = pkgEl.querySelector(".rel-section");
          if (rel) rel.innerHTML = renderRelations(pkgEl.dataset.pref);
          highlightRelations(pkgEl.dataset.pref);
        }
      });

      document.querySelectorAll(".level-body").forEach(body => {
        body.addEventListener("scroll", () => {
          updateScrollHints();
          scheduleLinks();
        }, { passive: true });
      });

      window.addEventListener("resize", updateScrollHints, { passive: true });
      document.getElementById("scroller").addEventListener("scroll", scheduleLevelNav, { passive: true });
      document.getElementById("levels-prev").addEventListener("click", () => scrollLevels(-1));
      document.getElementById("levels-next").addEventListener("click", () => scrollLevels(1));
      if (window.ResizeObserver) {
        const observer = new ResizeObserver(() => {
          scheduleLinks();
          scheduleLevelNav();
        });
        observer.observe(document.getElementById("levels"));
        observer.observe(document.getElementById("scroller"));
      } else {
        window.addEventListener("resize", () => {
          scheduleLinks();
          scheduleLevelNav();
        }, { passive: true });
      }
    }

    buildIndexes(ORDER_DATA);
    renderMeta(ORDER_DATA);
    renderLevels(ORDER_DATA);
    bindEvents();
  </script>
</body>
</html>
"""


def format_build_order_html(result):
    build_order = result["build_order"]
    template = Template(build_order_html, autoescape=select_autoescape(['html', 'xml']))
    cli_out_write(template.render(build_order=build_order, **theme_context()))
