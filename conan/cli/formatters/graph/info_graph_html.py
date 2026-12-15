graph_info_html = r"""
<!DOCTYPE html>
<html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>conan graph info</title>
        {{ conan_head }}
        <script src="https://cdnjs.cloudflare.com/ajax/libs/vis-network/9.1.9/standalone/umd/vis-network.min.js" integrity="sha512-iTgTmIgxyA2YehKNVbzLJx4j9SnuC5ihtRrtxVkXH/9nF3vXBN5YeNQp+6wufBWKD3u+roHVNOvWBMufQnBbug==" crossorigin="anonymous" referrerpolicy="no-referrer"></script>
    </head>

    <body>
        <style>
            @media print {
                #sidebar { display: none; }
                #container { display: block; height: auto; }
            }
            #container {
                display: grid;
                --sidebar-width: 340px;
                grid-template-columns: minmax(0, 1fr) var(--sidebar-width);
                grid-template-rows: auto auto minmax(0, 1fr);
                height: 100vh;
            }
            #container > .cn-header, #mylegend { grid-column: 1 / -1; }
            #mylegend { gap: 6px; }
            .legend-sep { width: 1px; height: 18px; margin: 0 6px; background: var(--cn-border-strong); }
            .chip { padding: 1px 8px; border: 1.5px solid var(--cn-muted); border-radius: 4px; background: var(--cn-surface); color: var(--cn-text);
                    font: 12px/1.5 var(--cn-mono); white-space: nowrap; }
            .chip.status { border-color: transparent; color: var(--cn-st-text); }
            #mynetwork { min-width: 0; min-height: 0; }
            #fit { position: fixed; right: calc(var(--sidebar-width) + 16px); bottom: 16px; box-shadow: var(--cn-shadow-lg); }
            #sidebar { background: var(--cn-surface); border-left: 1px solid var(--cn-border); min-height: 100%; height: 0; overflow-y: auto; padding: 4px 18px 18px; }
            #sidebar > div { margin: 10px 0; }
            #sidebar h3 { margin: 20px 0 10px; }
            #sidebar .cn-switch { font-size: 13.5px; }
            summary { cursor: pointer; color: var(--cn-muted); }
            #controls .vis-configuration-wrapper, #controls .vis-config-item { width: auto; float: none; }
            #controls .vis-config-range { width: 80px; }
            #controls .vis-config-rangeinput { width: 50px; }
            #controls { overflow: hidden; color: var(--cn-text-2); font-size: 12px; }
            #controls input { background: var(--cn-surface); color: var(--cn-text); border: 1px solid var(--cn-border-strong); border-radius: 4px; }
            #details { font-size: 13px; }
            .detail-title { font: 600 14px/1.4 var(--cn-mono); margin-bottom: 8px; word-break: break-all; color: var(--cn-heading); }
            #details pre { margin: 8px 0 0; padding: 8px; overflow: auto; background: var(--cn-surface-2); border: 1px solid var(--cn-border); border-radius: 6px; font-size: 12px; }
            .kv { display: grid; grid-template-columns: fit-content(45%) minmax(0, 1fr); column-gap: 10px; margin-top: 8px; }
            .kv > span, .kv > details { padding: 4px 0; border-bottom: 1px solid var(--cn-border); }
            .kv > details { grid-column: 1 / -1; }
            .kv .key, .kv .none { color: var(--cn-muted); overflow-wrap: break-word; }
            .kv .value { font: 12px/1.6 var(--cn-mono); white-space: pre-line; overflow-wrap: anywhere; }
            .kv summary { color: var(--cn-text); }
            .kv summary::after { content: " (" attr(data-count) ")"; color: var(--cn-muted); }
            .kv .kv { margin: 4px 0 2px 5px; padding-left: 10px; border-left: 2px solid var(--cn-border-strong); }
            .kv .kv > span, .kv .kv > details { padding: 2px 0; border-bottom: none; }
            #error:not(:empty) { border: 1px solid var(--cn-bad-line); background: var(--cn-bad-bg); color: var(--cn-text); border-radius: 8px; padding: 8px 12px; }
            #error strong { color: var(--cn-bad); }
            #error .cn-btn { display: flex; margin-top: 8px; }
        </style>

        <div id="container">
            <header class="cn-header">
                {{ conan_brand }}
                <span class="cn-sep"></span>
                <h2 class="cn-title">Dependency graph</h2>
                <div class="cn-header-meta" id="graph-stats"></div>
                {{ conan_theme_toggle }}
            </header>
            <div id="mylegend" class="cn-subbar"></div>
            <div id="mynetwork"></div>
            <button id="fit" class="cn-btn cn-noprint" onclick="network.fit({animation: true})">Fit to screen</button>
            <div id="sidebar">
                <div id="error" class="cn-noprint"></div>
                <h3 class="cn-label">Controls</h3>
                <div>
                    <label class="cn-switch">
                        <input type="checkbox" onchange="switchBuild()" id="show_build_requires" checked />
                        Show build-requires
                    </label>
                </div>
                <div>
                    <label class="cn-switch">
                        <input type="checkbox" onchange="switchTest()" id="show_test_requires" checked />
                        Show test-requires
                    </label>
                </div>
                <div>
                    <label class="cn-switch">
                        <input type="checkbox" onchange="switchTransitive()" id="show_transitive_requires" />
                        Show transitive-requires
                    </label>
                </div>
                <div>
                    <label class="cn-switch">
                        <input type="checkbox" onchange="collapsePackages()" id="collapse_packages" />
                        Group packages
                    </label>
                </div>
                <div>
                    <label class="cn-switch">
                        <input type="checkbox" onchange="showPackageType()" id="show_package_type" />
                        Show package type
                    </label>
                </div>
                <div>
                    <label class="cn-switch">
                        <input type="checkbox" onchange="showSubgraph()" id="show_subgraph" />
                        Show subgraph
                    </label>
                </div>
                <div>
                    <input type="search" class="cn-input" placeholder="Search packages..." oninput="searchPackages(this)" onkeydown="onSearchKeyDown(event)">
                </div>
                <div>
                    <input type="search" class="cn-input" placeholder="Exclude packages..." title="Add a comma to exclude an additional package" oninput="excludePackages(this)">
                </div>
                <div>
                    <details>
                    <summary>Extra graph controls</summary>
                    <div id="controls" class="controls"></div>
                    </details>
                </div>

                <div id="details-container" class="cn-noprint">
                    <h3 class="cn-label">Information</h3>
                    <div id="details">
                    </div>
                </div>
            </div>
        </div>

        <script type="text/javascript">
            const graph_data = {{ deps_graph | tojson }};
            let hide_build = false;
            let hide_test = false;
            let show_transitive = false;
            let search_pkgs = null;
            let focus_search = false;
            let excluded_pkgs = null;
            let collapse_packages = false;
            let show_package_type = false;
            let show_subgraph = false;
            const status_vars = {Cache: "cache", Download: "download", Build: "build", Missing: "missing", Update: "update",
                                 Skip: "skip", Editable: "editable", EditableBuild: "editable-build", Invalid: "invalid",
                                 Platform: "platform"};
            let color_map = {};
            let theme = {};
            function readTheme() {
                for (const [status, name] of Object.entries(status_vars)) {
                    color_map[status] = conanColor("--cn-st-" + name);
                }
                theme = {text: conanColor("--cn-text"), muted: conanColor("--cn-muted"), accent: conanColor("--cn-accent"),
                         surface: conanColor("--cn-surface"), line: conanColor("--cn-border-strong"), bg: conanColor("--cn-bg"),
                         statusText: conanColor("--cn-st-text")};
            }
            readTheme();
            let global_edges = {};
            let collapsed_packages = null;
            function define_data(){
                let nodes = [];
                let edges = [];
                collapsed_packages = {"build": {}, "host": {}};
                let targets = {};
                global_edges = {};
                let edge_counter = Math.max(...Object.keys(graph_data["nodes"])) + 1;
                let conflict=null;
                let provide_conflict=null;
                let missing_error=null;
                let loop_error=null;
                if (graph_data["error"] && graph_data["error"]["type"] == "conflict")
                    conflict = graph_data["error"];
                else if (graph_data["error"] && graph_data["error"]["type"] == "provide_conflict")
                    provide_conflict = graph_data["error"];
                else if (graph_data["error"] && graph_data["error"]["type"] == "missing")
                    missing_error = graph_data["error"];
                else if (graph_data["error"] && graph_data["error"]["type"] == "loop")
                    loop_error = [graph_data["error"]['node']['label'], graph_data["error"]['require']['name']];
                for (const [node_id, node] of Object.entries(graph_data["nodes"])) {
                    if (node.context == "build" && hide_build) continue;
                    if (node.test && hide_test) continue;
                    let shape = node.context == "build" || node.test ? "ellipse" : "box";
                    let label = getNodeLabel(node);
                    if (collapse_packages) {
                        let existing = collapsed_packages[node.context][label];
                        targets[node_id] = existing;
                        if (existing) continue;
                        collapsed_packages[node.context][label] = node_id;
                    }
                    if (excluded_pkgs) {
                        let patterns = excluded_pkgs.split(',')
                            .map(pattern => pattern.trim())
                            .filter(pattern => pattern.length > 0)
                            .map(pattern => pattern.replace(/[-\/\\^$*+?.()|[\]{}]/g, '\\$&'));
                        if (patterns.some(pattern => label.match(pattern))) {
                            continue;
                        }
                    }
                    if (show_package_type) {
                         label = "<b>" + label + "\n" + "<i>" + node.package_type + "</i>";
                    }
                    borderWidth = 1;
                    borderColor = theme.muted;
                    font = {multi: 'html', color: node.binary == "Skip" ? theme.text : theme.statusText};
                    shapeProperties = {};
                    let color = color_map[node.binary]
                    if (conflict && conflict.branch1.dst_id == node_id){
                        font.color = "white";
                        color = "Black";
                        shape = "circle";
                    }
                    if (provide_conflict && provide_conflict.node.id == node_id){
                        font.color = "white";
                        color = "Black";
                        shape = "circle";
                    }
                    if (search_pkgs) {
                        let patterns = search_pkgs.split(',')
                            .map(pattern => pattern.trim())
                            .filter(pattern => pattern.length > 0)
                            .map(pattern => pattern.replace(/[-\/\\^$*+?.()|[\]{}]/g, '\\$&'));
                        if (patterns.some(pattern => label.match(pattern))) {
                            borderWidth = 3;
                            borderColor = "Magenta";
                            if (focus_search) {
                                focus_search = node_id;
                            }
                        }
                    }
                    if (node.test) {
                        shapeProperties = {borderDashes: true};
                    }
                    if (node.vendor) {
                        borderColor = "Red";
                        shapeProperties = {borderDashes: [3,5]};
                        borderWidth = 2;
                    }
                    nodes.push({
                        id: node_id,
                        font: font,
                        label: label,
                        shape: shape,
                        shapeProperties: shapeProperties,
                        borderWidth: borderWidth,
                        color: {border: borderColor, background: color,
                                highlight: {background: color, border: theme.accent}},
                    });
                }
                for (const [node_id, node] of Object.entries(graph_data["nodes"])) {
                    for (const [dep_id, dep] of Object.entries(node["dependencies"])) {
                        if (dep.direct){
                            let target_id = targets[dep_id] || dep_id;
                            edges.push({id: edge_counter, from: node_id, to: target_id,
                                        color: {color: theme.muted, highlight: theme.accent}});
                            global_edges[edge_counter++] = dep;
                        }
                        if (show_transitive && dep.direct === false){
                            let target_id = targets[dep_id] || dep_id;
                            edges.push({id: edge_counter, from: node_id, to: target_id,
                                        color: {color: theme.line, highlight: theme.muted},
                                        dashes: true});
                            global_edges[edge_counter++] = dep;
                        }
                        if (loop_error && loop_error[1] == node["name"] && loop_error[0] == dep["ref"]) {
                            let target_id = targets[dep_id] || dep_id;
                            edges.push({id: edge_counter, from: node_id, to: target_id,
                                        color: {color: "Red", highlight: "Red"},
                                        smooth: { enabled: true, type: 'curvedCW', roundness: 0.4 },
                                        arrows: "from",
                                        label: "loop",
                                        title: "loop"});
                            global_edges[edge_counter++] = dep;
                        }
                    }
                }
                if (conflict) {
                    let conflict_id = null;
                    if (conflict.branch1.dst_id) { // already created conflict node
                        conflict_id = conflict.branch1.dst_id;
                    }
                    else {
                        conflict_id = "conflict_id";
                        nodes.push({
                            id: conflict_id,
                            font: {color: "white"},
                            label: conflict.name,
                            shape: "circle",
                            color: {background: "black",
                                    highlight: {background: "black", border: theme.accent}},
                        });
                        edges.push({id: edge_counter, from: conflict.branch1.src_id, to: conflict_id,
                                    color: {color: "Red", highlight: "Red"},
                                    label: conflict.branch1.require.ref});
                        global_edges[edge_counter++] = conflict.branch1.require;
                    }
                    edges.push({id: edge_counter, from: conflict.branch2.src_id, to: conflict_id,
                                color: {color: "Red", highlight: "Red"},
                                label: conflict.branch2.require.ref});
                    global_edges[edge_counter++] = conflict.branch2.require;
                }
                if (provide_conflict) {
                    // The nodes are already there, we'll just add an edge to the conflict node
                    edges.push({id: edge_counter,
                                from: provide_conflict.conflicting_node.id,
                                to: provide_conflict.node.id,
                                color: {color: "Red", highlight: "Red"},
                                label: provide_conflict.provided,
                                title: "Both nodes provide the same requirement: " + provide_conflict.provided.join(", "),
                                dashes: true});
                    global_edges[edge_counter++] = {"provided": provide_conflict.provided};
                }
                if(missing_error) {
                    nodes.push({
                        id: "missing_node",
                        font: {multi: 'html', color: "white"},
                        label: missing_error["require"]["ref"],
                        shape: "Circle",
                        color: {background: "Black"},
                    });
                    edges.push({id: edge_counter,
                                from: missing_error["node"]["id"],
                                to: "missing_node",
                                color: {color: "Red", highlight: "Red"},
                                label: "missing",
                                title: "missing",
                                dashes: true});
                    global_edges[edge_counter++] = {"missing": missing_error["error"]};
                }
                return {nodes: new vis.DataSet(nodes), edges: new vis.DataSet(edges)};
            };
            function define_legend() {
                const item = (label, style, cls) => `<span class="chip ${cls || ''}" style="${style || ''}">${label}</span>`;
                let html = item("require") + item("tool-require", "border-radius: 9px") +
                           item("test-require", "border-radius: 9px; border-style: dashed") +
                           item("vendor", "border: 1.5px dashed Red") + '<span class="legend-sep"></span>';
                for (const [status, name] of Object.entries(status_vars)) {
                    html += item(status, `background: var(--cn-st-${name})`, status == "Skip" ? "" : "status");
                }
                html += item("Conflict", "border-radius: 9px; background: Black; color: white");
                document.getElementById('mylegend').insertAdjacentHTML("beforeend", html);
            }
            const isEmpty = (v) => v === null || v === "" || (typeof v === "object" && Object.keys(v).length === 0);
            const isComplex = (v) => typeof v === "object" && !isEmpty(v) &&
                                     !(Array.isArray(v) && v.every(x => typeof x !== "object" || x === null));
            function renderEntries(obj, depth = 0) {
                // Render a (nested) object as a key/value grid, with collapsible sub-sections
                const kv = document.createElement('div');
                kv.className = "kv";
                for (const [key, value] of Object.entries(obj)) {
                    if (isComplex(value)) {
                        const section = document.createElement('details');
                        section.open = depth == 0 && JSON.stringify(value).length < 400;
                        const summary = document.createElement('summary');
                        // dependencies are indexed by node id, show their reference instead
                        summary.textContent = /^\d+$/.test(key) && value.ref ? value.ref : key;
                        summary.dataset.count = Object.keys(value).length;
                        section.append(summary, renderEntries(value, depth + 1));
                        kv.append(section);
                        continue;
                    }
                    const k = document.createElement('span');
                    k.className = "key";
                    k.textContent = key;
                    const v = document.createElement('span');
                    v.className = isEmpty(value) ? "value none" : "value";
                    v.textContent = isEmpty(value) ? "-" : Array.isArray(value) ? value.join("\n") : String(value);
                    kv.append(k, v);
                }
                return kv;
            }
            function showDetails(title, obj) {
                const control = document.getElementById("details");
                control.innerHTML = obj ? "" : "Click on one package or edge to show information";
                if (!obj) return;
                const name = document.createElement('div');
                name.className = "detail-title";
                name.textContent = title;
                const formatted = renderEntries(obj);
                const raw = document.createElement('pre');
                raw.textContent = JSON.stringify(obj, undefined, 2);
                raw.hidden = true;
                const toggle = document.createElement('button');
                toggle.className = "cn-btn cn-btn--sm";
                toggle.textContent = "Raw JSON";
                toggle.onclick = () => {
                    raw.hidden = !raw.hidden;
                    formatted.hidden = !raw.hidden;
                    toggle.textContent = raw.hidden ? "Raw JSON" : "Formatted";
                };
                const copy = toggle.cloneNode();
                copy.textContent = "Copy";
                copy.onclick = () => navigator.clipboard.writeText(raw.textContent).then(
                    () => copy.textContent = "Copied!",
                    () => copy.textContent = "Copy failed"
                ).finally(() => setTimeout(() => copy.textContent = "Copy", 1500));
                control.append(name, toggle, " ", copy, formatted, raw);
            }
            showDetails();
            define_legend();
            if (graph_data["error"]) {
                const error = graph_data["error"];
                const label = (id) => graph_data["nodes"][id] ? getNodeLabel(graph_data["nodes"][id]) : id;
                const messages = {  // [message, node to focus]
                    conflict: () => [`Version conflict: ${error.branch2.require.ref} required by ${label(error.branch2.src_id)} ` +
                                     `conflicts with ${error.branch1.require.ref} required by ${label(error.branch1.src_id)}`,
                                     error.branch1.dst_id || "conflict_id"],
                    provide_conflict: () => [`Provide conflict: ${label(error.node.id)} and ${label(error.conflicting_node.id)} ` +
                                             `both provide ${error.provided.join(", ")}`, error.node.id],
                    missing: () => [`Package ${error.require.ref} required by ${label(error.node.id)} not resolved: ${error.error}`,
                                    "missing_node"],
                    loop: () => [`Loop in the graph: ${label(error.node.id)} requires ${error.require.ref}, ` +
                                 `which is already one of its ancestors`, error.node.id],
                };
                const [message, node_id] = messages[error.type] ? messages[error.type]() : [error.type, null];
                const box = document.getElementById("error");
                box.innerHTML = "<strong>Error:</strong> ";
                box.append(message);
                if (node_id) {
                    const show = document.createElement('button');
                    show.className = "cn-btn cn-btn--sm";
                    show.textContent = "Show in graph";
                    show.onclick = () => {
                        if (network.findNode(node_id).length == 0) return;  // hidden by the filters
                        network.selectNodes([node_id]);
                        network.focus(node_id, {scale: 1, animation: true});
                    };
                    box.append(show);
                }
            }
            let container = document.getElementById('mynetwork');
            let controls = document.getElementById('controls');

            let options = {
                autoResize: true,
                locale: 'en',
                edges: {
                    font: {color: theme.text, strokeColor: theme.bg},
                    arrows: { to: {enabled: true, scaleFactor: 0.6} },
                    smooth: { enabled: false}
                },
                nodes: {font: {'face': 'JetBrains Mono, ui-monospace, Menlo, Consolas, monospace', 'align': 'left', 'color': theme.statusText},
                        margin: {top: 8, bottom: 8, left: 12, right: 12}, shapeProperties: {borderRadius: 6}},
                layout: {
                    "hierarchical": {
                        enabled: true,
                        sortMethod: "directed",
                        direction: "DU",
                        nodeSpacing: 170,
                        blockShifting: true,
                        edgeMinimization: true,
                        shakeTowards: "roots",
                    }
                },
                physics: { enabled: false},
                configure: {
                    enabled: true,
                    filter: 'layout physics',
                    showButton: false,
                    container: controls
                }
            };

            let data = define_data();
            let network = new vis.Network(container, data, options);
            // With "DU" direction vis stores levelSeparation as negative, show the real value in the slider
            const getConfigValue = network.configurator._getValue.bind(network.configurator);
            network.configurator._getValue = (path) => path.at(-1) === "levelSeparation" ?
                Math.abs(getConfigValue(path)) : getConfigValue(path);
            network.setOptions({configure: options.configure});

            network.on('click', function (properties) {
                let ids = properties.nodes;
                let ids_edges = properties.edges;
                if (graph_data["nodes"][ids[0]]) {
                    showDetails(getNodeLabel(graph_data["nodes"][ids[0]]), graph_data["nodes"][ids[0]]);
                    if (show_subgraph) {
                        setSubgraphSelectionFromNode(ids[0]);
                    }
                } else if (global_edges[ids_edges[0]]) {
                    const edge = data.edges.get(ids_edges[0]);
                    const src = graph_data["nodes"][edge.from];
                    showDetails((src ? getNodeLabel(src) : edge.from) + " \u2192 " +
                                (global_edges[ids_edges[0]].ref || edge.to), global_edges[ids_edges[0]]);
                } else {
                    showDetails();
                }
            });
            function draw() {
                let scale = network.getScale();
                let viewPos = network.getViewPosition();
                data = define_data();
                network.setData(data);
                network.redraw();
                network.moveTo({position: viewPos, scale: scale});
                // If we have found a package to focus, we need to move the view
                if (typeof focus_search === "string") {
                    network.focus(focus_search, {animation: true, locked: false});
                }
            }
            function switchBuild() {
                hide_build = !hide_build;
                draw();
            }
            function switchTest() {
                hide_test = !hide_test;
                draw();
            }
            function switchTransitive() {
                show_transitive = !show_transitive;
                draw();
            }
            function collapsePackages() {
                collapse_packages = !collapse_packages;
                draw();
            }
            const debounce = (func, delay) => {
                let timeout;
                return function(...args) {
                    clearTimeout(timeout);
                    timeout = setTimeout(() => func.apply(this, args), delay);
                };
            };
            const debouncedDraw = debounce(draw, 300);
            function searchPackages(e) {
                search_pkgs = e.value;
                debouncedDraw();
            }
            function onSearchKeyDown(event) {
                if (event.key === "Enter") {
                    focus_search = true;
                    draw();
                    focus_search = false;
                }
            }
            function excludePackages(e) {
                excluded_pkgs = e.value;
                debouncedDraw();
            }
            function showPackageType(e) {
                show_package_type = !show_package_type;
                draw();
            }
            function showSubgraph(e) {
                show_subgraph = !show_subgraph;
                draw();
            }
            function showhideclass(id) {
                let elements = document.getElementsByClassName(id)
                for (let i = 0; i < elements.length; i++) {
                    elements[i].style.display = (elements[i].style.display != 'none') ? 'none' : 'block';
                }
            }
            function getNodeLabel(node) {
                let label = null;
                if (node["name"])
                    label =  node["name"] + "/" + node["version"];
                else if (node["ref"])
                    label = node["ref"];
                else
                    label = node.recipe == "Consumer"? "conanfile": "CLI";
                return label;
            }
            function setSubgraphSelectionFromNode(starting_node_id) {
                let node_id_list = [starting_node_id];
                let seen_nodes = [];
                let seen_edges = [];
                while (node_id_list.length > 0) {
                    const node_id = node_id_list.pop();
                    // The node might be hidden
                    if (network.findNode(node_id).length == 0) continue;
                    if (node_id !== undefined && !seen_nodes.includes(node_id)) {
                        const node = graph_data["nodes"][node_id];
                        seen_nodes.push(node_id);
                        for (let dep_id in node["dependencies"]) {
                            // Collapsed dependencies dont have an edge to the matching id, find which
                            if (collapse_packages) {
                                const dep_node = graph_data["nodes"][dep_id];
                                const context = dep_node["context"];
                                const label = getNodeLabel(dep_node);
                                dep_id = collapsed_packages[context][label];
                            }
                            node_id_list.push(dep_id);
                        }
                        const edges = network.getConnectedEdges(node_id);
                        for (let edge_id of edges) {
                            const connectedNodes = network.getConnectedNodes(edge_id);
                            // Only select edges that have a fromId (0th index) equal to current node
                            if (!seen_edges.includes(edge_id) && connectedNodes[0] === node_id) {
                                seen_edges.push(edge_id);
                            }
                        }
                    }
                }
                network.setSelection({nodes: seen_nodes, edges: seen_edges},
                                     {unselectAll: true, highlightEdges: false});
            }
            document.getElementById("graph-stats").innerHTML =
                `<span class="cn-pill"><b>${Object.keys(graph_data["nodes"]).length}</b> nodes</span>`;
            function recolor() {
                readTheme();
                network.setOptions({edges: {font: {color: theme.text, strokeColor: theme.bg}}});
                const fresh = define_data();
                data.nodes.update(fresh.nodes.get().filter(n => data.nodes.get(n.id))
                                       .map(({id, color, font}) => ({id, color, font})));
                data.edges.update(fresh.edges.get().filter(e => data.edges.get(e.id))
                                       .map(({id, color}) => ({id, color})));
            }
            document.addEventListener("conan-theme", recolor);
            window.addEventListener("load", () => {
               draw();
            });
        </script>
    </body>
</html>
"""
