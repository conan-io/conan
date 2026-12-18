list_packages_html_template = r"""
<!DOCTYPE html>
<html lang="en">

<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>conan list results</title>
    {{ conan_head }}
    <style>
        body { display: flex; flex-direction: column; min-height: 100vh; }
        .cli-args { max-width: 55vw; overflow: hidden; text-overflow: ellipsis; }
        .layout { flex: 1; display: grid; grid-template-columns: 320px minmax(0, 1fr); align-items: start; }
        #leftmenu { position: sticky; top: 56px; height: calc(100vh - 56px); overflow-y: auto; padding: 16px;
                    background: var(--cn-surface); border-right: 1px solid var(--cn-border); }
        #rightmenu { padding: 24px 28px; min-width: 0; }
        .origin { margin-bottom: 18px; }
        .origin > .cn-label { display: block; margin-bottom: 6px; }
        .origin pre { margin: 0; white-space: pre-wrap; color: var(--cn-bad); font-size: 12px; }
        details.reference { margin-bottom: 2px; }
        details.reference > summary { display: flex; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 8px; cursor: pointer;
                                      font: 600 13px var(--cn-mono); color: var(--cn-text); list-style: none; }
        details.reference > summary::-webkit-details-marker { display: none; }
        details.reference > summary::before { content: ""; width: 6px; height: 6px; border-right: 2px solid var(--cn-muted); border-bottom: 2px solid var(--cn-muted);
                                              transform: rotate(-45deg); transition: transform .15s; flex: none; }
        details.reference[open] > summary::before { transform: rotate(45deg); }
        details.reference > summary:hover { background: var(--cn-surface-2); }
        .revisions { margin: 2px 0 8px 14px; padding-left: 8px; border-left: 1px solid var(--cn-border-strong); }
        .rev { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 5px 8px; margin: 1px 0; border-radius: 8px;
               color: var(--cn-text-2); font-size: 12px; cursor: pointer; }
        .rev:hover { background: var(--cn-surface-2); text-decoration: none; }
        .rev.active { background: var(--cn-accent-soft); color: var(--cn-info); }
        .rev .rev-id { font: 600 12px var(--cn-mono); }
        .rev .rev-date { color: var(--cn-muted); font-size: 11px; }
        .rev.active .rev-date { color: inherit; opacity: .8; }
        .pane { display: none; }
        .pane.active { display: block; }
        .pane h3 { margin: 0 0 14px; font-size: 18px; font-weight: 700; letter-spacing: -.02em; color: var(--cn-heading); }
        .pane h3.json-title { margin-top: 28px; font-size: 14px; }
        .filters { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 18px; }
        .filters .cn-label { margin-right: 4px; }
        .filter { display: inline-flex; align-items: center; gap: 7px; padding: 3px 11px 3px 9px; border-radius: 999px; cursor: pointer; user-select: none;
                  border: 1px solid var(--cn-border-strong); background: var(--cn-surface); color: var(--cn-text-2); font: 500 12px/1.6 var(--cn-mono); }
        .filter:hover { border-color: var(--cn-accent); }
        .filter:has(input:checked) { background: var(--cn-info-bg); border-color: var(--cn-info-line); color: var(--cn-info); }
        .filter input { margin: 0; accent-color: var(--cn-accent-solid); }
        .package { padding: 14px 16px; margin-bottom: 10px; }
        .package h4 { margin: 0 0 8px; font: 650 13px var(--cn-mono); color: var(--cn-text); overflow-wrap: anywhere; }
        .package .badges { display: flex; flex-wrap: wrap; gap: 6px; }
        .package .pkg-revisions { margin: 12px 0 0; padding: 10px 0 0; list-style: none; border-top: 1px solid var(--cn-border); font-size: 12px; color: var(--cn-muted); }
        .package .pkg-revisions li { padding: 1px 0; }
        .package .pkg-revisions code { color: var(--cn-text); font-size: 12px; }
        pre.json { margin: 0; padding: 14px 16px; overflow: auto; max-height: 480px; background: var(--cn-surface); color: var(--cn-text-2);
                   border: 1px solid var(--cn-border); border-radius: var(--cn-radius); font-size: 12px; line-height: 1.55; }
        .empty { padding: 80px 20px; text-align: center; color: var(--cn-muted); }
        @media (max-width: 800px) {
            .layout { grid-template-columns: 1fr; }
            #leftmenu { position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--cn-border); }
        }
    </style>
    <script>
        var list_results = {{ results| safe }};

        function esc(text) {
            return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
        }

        function replaceChars(origin, ref) {
            return origin + "_" + ref.replaceAll(".", "_").replaceAll("/", "_").replaceAll("#", "_").replaceAll("@", "_").replaceAll(":", "_").replaceAll(" ", "_")
        }

        function getPackagesCount(revInfo) {
            if ("packages" in revInfo) {
                return Object.keys(revInfo["packages"]).length;
            }
            return 0;
        }

        function formatDate(timeStamp) {
            var options = {
                year: "numeric",
                month: "2-digit",
                day: "2-digit",
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
                hour12: false
            };
            return new Date(timeStamp * 1000).toLocaleDateString(undefined, options);
        }

        function getInfoFieldsBadges(info) {
            let style = '';
            let badges = '';
            for (property of ["settings", "options"]) {
                if (property in info) {
                    for (const [key, value] of Object.entries(info[property])) {
                        style = (key == 'os') ? 'cn-pill--accent' : '';
                        badges += `<span class="cn-pill ${style}">${esc(key)}: ${esc(value)}</span>`
                    }
                }
            }
            return badges;
        }

        function isSubset(setA, setB) {
            for (let elem of setA) {
                if (!setB.has(elem)) {
                    return false;
                }
            }
            return true;
        }

        function isFiltered(info, filters) {
            if (filters.length == 0) {
                return false;
            }
            packageProperties = [];
            for (property of ["settings", "options"]) {
                if (property in info) {
                    for (const [key, value] of Object.entries(info[property])) {
                        packageProperties.push(`${key}=${value}`);
                    }
                }
            }
            packageSet = new Set(packageProperties);
            filtersSet = new Set(filters);
            if (isSubset(filtersSet, packageSet)) {
                return false;
            }
            return true;
        }

        function getUniqueSettingsOptions(revInfo) {
            let options = new Set();
            let settings = new Set();
            for (const [package, packageInfo] of Object.entries(revInfo["packages"])) {
                let info = packageInfo["info"];
                if ("options" in info) {
                    for (const [key, value] of Object.entries(info["options"])) {
                        options.add(`${key}=${value}`)
                    }
                }
                if ("settings" in info) {
                    for (const [key, value] of Object.entries(info["settings"])) {
                        settings.add(`${key}=${value}`)
                    }
                }
            }
            return [options, settings]
        }

        function getFilters(revID, revInfo) {
            let options_settings = getUniqueSettingsOptions(revInfo);
            let options = Array.from(options_settings[0]);
            let settings = Array.from(options_settings[1]);
            let filter = `<span class="cn-label">Filter packages</span>`
            for (setting of settings.concat(options)) {
                filter += `<label class="filter"><input type="checkbox" id="${esc(revID)}#${esc(setting)}" value="${esc(setting)}">${esc(setting)}</label>`
            }
            return filter;
        }

        let activeRevision = {};
        let tabsInfo = {};

        function filterPackages() {
            const activeTab = document.querySelector('.pane.active');
            const packageList = activeTab.querySelector('.package-list');
            activeRevision.revision = tabsInfo[activeTab.getAttribute('id')].revision;
            activeRevision.revInfo = tabsInfo[activeTab.getAttribute('id')].revInfo;
            packageList.innerHTML = getPackagesList(activeRevision.revision, activeRevision.revInfo);
        }

        function getPackagesList(revision, revInfo) {
            const checkboxes = document.querySelectorAll('input[type="checkbox"]');
            filters = [];
            checkboxes.forEach(function (checkbox) {
                if (checkbox.checked) {
                    filters.push(checkbox.value)
                }
            })

            activeRevInfo = revInfo;
            let packageList = ``;
            for (const [package, packageInfo] of Object.entries(revInfo["packages"])) {

                if (!isFiltered(packageInfo["info"], filters)) {
                    packageList += `<div class="cn-card package">`;
                    packageList += `<h4>${esc(package)}</h4>`;
                    packageList += `<div class="badges">${getInfoFieldsBadges(packageInfo["info"])}</div>`;

                    if ("revisions" in packageInfo) {
                        packageList += `<ul class="pkg-revisions">`;
                        for (const [packageRev, packageRevInfo] of Object.entries(packageInfo["revisions"])) {
                            packageList += `<li>Package revision <code>${esc(packageRev)}</code> (${formatDate(packageRevInfo["timestamp"])})</li>`;
                        }
                        packageList += `</ul>`;
                    }
                    packageList += `</div>`;
                }
            }
            return packageList;
        }

        function getTabContent(tabID, revID, revInfo) {

            let tabContent = `<section class="pane" id="${esc(tabID)}">`;

            if ("packages" in revInfo && Object.entries(revInfo["packages"]).length > 0) {

                tabContent += `<h3>Packages for revision ${esc(revID)}</h3>`;

                tabContent += `<div class="filters">${getFilters(revID, revInfo)}</div>`;

                tabContent += `<div class="package-list">`;
                tabContent += getPackagesList(revID, revInfo);
                tabContent += `</div>`;

            }
            tabContent += `<h3 class="json-title">JSON</h3>`;
            tabContent += `<pre class="json">${esc(JSON.stringify(revInfo, null, 2))}</pre>`;
            tabContent += `</section>`
            return tabContent;
        }

        let menu = ``;
        let tabs = ``;

        for (const [origin, references] of Object.entries(list_results)) {
            if (Object.keys(references).length > 0) {
                menu += `<div class="origin"><span class="cn-label">${esc(origin)}</span>`;
                if ("error" in references) {
                    menu += `<pre>${esc(references["error"])}</pre>`;
                }
                else {
                    for (const [reference, revisions] of Object.entries(references)) {
                        let originStr = origin.replaceAll(" ", "_");
                        const refLink = replaceChars(originStr, reference);

                        menu += `<details class="reference" id="left_${esc(refLink)}"><summary>${esc(reference)}</summary><div class="revisions">`;

                        if ("revisions" in revisions) {
                            for (const [revision, revInfo] of Object.entries(revisions["revisions"])) {
                                let packageCount = getPackagesCount(revInfo);
                                packageBadge = (packageCount == 0) ? '' : `<span class="cn-pill cn-pill--ok">${packageCount}</span>`;
                                let tabID = `${originStr}_${revision}`;
                                menu += `<a class="rev" id="left_${esc(revision)}" href="#${esc(tabID)}" data-pane="${esc(tabID)}"><span><span class="rev-id">${esc(revision.substring(0, 6))}</span> <span class="rev-date">${formatDate(revInfo["timestamp"])}</span></span>${packageBadge}</a>`;

                                tabsInfo[tabID] = { "revision": revision, "revInfo": revInfo }
                                tabs += getTabContent(tabID, revision, revInfo);
                            }
                        }
                        menu += `</div></details>`;
                    }

                }

                menu += `</div>`;
            }
        }

        document.addEventListener("DOMContentLoaded", function () {
            let leftMenu = document.getElementById("leftmenu");
            let rightMenu = document.getElementById("rightmenu");
            leftMenu.innerHTML = menu;
            rightMenu.innerHTML = tabs + `<div class="empty" id="empty">Select a revision to see its packages</div>`;

            leftMenu.querySelectorAll('a.rev').forEach(function (link) {
                link.addEventListener('click', function (event) {
                    event.preventDefault();
                    leftMenu.querySelectorAll('a.rev.active').forEach(function (item) { item.classList.remove('active'); });
                    rightMenu.querySelectorAll('.pane.active').forEach(function (item) { item.classList.remove('active'); });
                    link.classList.add('active');
                    document.getElementById(link.dataset.pane).classList.add('active');
                    document.getElementById('empty').hidden = true;
                })
            })

            const checkboxes = document.querySelectorAll('input[type="checkbox"]');
            checkboxes.forEach(function (checkbox) {
                checkbox.addEventListener('change', function () {
                    filterPackages();
                });
            });

        });
    </script>
</head>

<body>
    <header class="cn-header">
        {{ conan_brand }}
        <span class="cn-sep"></span>
        <h2 class="cn-title">Package list</h2>
        <div class="cn-header-meta">
            <span class="cn-pill cli-args" title="conan list: {{ cli_args }}">conan list: {{ cli_args }}</span>
        </div>
        {{ conan_theme_toggle }}
    </header>

    <div class="layout">
        <nav id="leftmenu"></nav>
        <main id="rightmenu"></main>
    </div>

    {{ conan_footer(version) }}
</body>

</html>
"""
