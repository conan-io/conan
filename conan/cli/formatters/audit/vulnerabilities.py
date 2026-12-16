import json

from jinja2 import select_autoescape, Template

from conan.api.output import cli_out_write, Color
from conan.cli.formatters.html_theme import theme_context


severity_order = {
    "Critical": 4,
    "High": 3,
    "Medium": 2,
    "Low": 1
}


def text_vuln_formatter(result):

    severity_colors = {
        "Critical": Color.BRIGHT_RED,
        "High": Color.RED,
        "Medium": Color.BRIGHT_YELLOW,
        "Low": Color.BRIGHT_CYAN
    }

    def wrap_and_indent(txt, limit=80, indent=2):
        txt = txt.replace("\n", " ").strip()
        if len(txt) <= limit:
            return " " * indent + txt
        lines = []
        while len(txt) > limit:
            split_index = txt.rfind(" ", 0, limit)
            if split_index == -1:
                split_index = limit
            lines.append(" " * indent + txt[:split_index].strip())
            txt = txt[split_index:].strip()
        lines.append(" " * indent + txt)
        return "\n".join(lines)

    total_vulns = 0
    summary_lines = []

    for ref, pkg_info in result["data"].items():
        edges = pkg_info.get("vulnerabilities", {}).get("edges", [])
        count = len(edges)

        border_line = "*" * (len(ref) + 4)
        cli_out_write("\n" + border_line, fg=Color.BRIGHT_WHITE)
        cli_out_write(f"* {ref} *", fg=Color.BRIGHT_WHITE)
        cli_out_write(border_line, fg=Color.BRIGHT_WHITE)

        if "error" in pkg_info:
            details = pkg_info["error"].get("details", "")
            cli_out_write(f"\n{details}\n", fg=Color.BRIGHT_YELLOW)
            continue

        if not count:
            cli_out_write("\nNo vulnerabilities found.\n", fg=Color.BRIGHT_GREEN)
            continue

        total_vulns += count
        summary_lines.append(
            f"{ref} {count} {'vulnerability' if count == 1 else 'vulnerabilities'} found")
        cli_out_write(f"\n{count} {'vulnerability' if count == 1 else 'vulnerabilities'} found:\n",
                      fg=Color.BRIGHT_YELLOW)

        sorted_vulns = sorted(edges,
                              key=lambda v: -severity_order.get(v["node"].get("severity", "Medium"),
                                                                2))

        for vuln in sorted_vulns:
            node = vuln["node"]
            name = node["name"]
            sev = node.get("severity", "Medium")
            sev_color = severity_colors.get(sev, Color.BRIGHT_YELLOW)
            cvss = node.get("cvss", {})
            preferred_score = cvss.get("preferredBaseScore")
            score_txt = f" - {preferred_score}" if preferred_score else ""
            desc = node.get("description", "")
            desc = (desc[:240] + "...") if len(desc) > 240 else desc
            desc_wrapped = wrap_and_indent(desc)
            is_withdrawn = node.get("withdrawn", False)
            published_at = node.get("publishedAt")

            cli_out_write(f"- {name}", fg=Color.BRIGHT_WHITE, endline="")
            if is_withdrawn:
                cli_out_write(" [WITHDRAWN]", fg=Color.BRIGHT_CYAN, endline="")
            cli_out_write(f" (Severity: {sev}{score_txt})", fg=sev_color)
            advisories = node.get("advisories", {})
            jfrog_advisories = [adv for adv in advisories
                                if adv.get("name", "").startswith("JFSA-")]
            for adv in jfrog_advisories:
                if adv.get("shortDescription"):
                    cli_out_write(f"  Summary provided by JFrog Research ({adv['name']})",
                                  fg=Color.BRIGHT_GREEN)
                    cli_out_write(wrap_and_indent(f"Short description: {adv['shortDescription']}",
                                                  indent=4))
                    if adv.get("severity"):
                        cli_out_write(f"    Severity: ", endline="")
                        cli_out_write(adv['severity'], fg=severity_colors.get(adv['severity']))
                        reasons = adv.get("impactReasons", [])
                        if reasons:
                            cli_out_write(f"    Impact reasons:")
                            for reason in reasons:
                                cli_out_write(wrap_and_indent(f"* {reason['name']}", indent=8),
                                              fg=Color.GREEN if reason['isPositive'] else Color.RED)
                    if result["provider_url"]:
                        expected_url = (result["provider_url"].rstrip("/")
                                        + f"/ui/catalog/vulnerabilities/details/{adv['name']}")
                        cli_out_write(f"    Url: {expected_url}")
                    cli_out_write("")

            cli_out_write("\n" + desc_wrapped)

            if published_at:
                cli_out_write(f"  Published at: ", endline="", fg=Color.BRIGHT_BLUE)
                cli_out_write(published_at)

            references = node.get("references")
            if references:
                cli_out_write(f"  url: ", endline="", fg=Color.BRIGHT_BLUE)
                cli_out_write(references[0])

            vulnerable_packages = node.get("vulnerablePackages")
            if vulnerable_packages:
                fix_versions = [fix['version']
                                for fix_edge in vulnerable_packages.get("edges", [])
                                for fix in fix_edge['node'].get("fixVersions", [])]
                if fix_versions:
                    cli_out_write(f"  fixed in version(s): ", endline="", fg=Color.BRIGHT_BLUE)
                    cli_out_write(', '.join(fix_versions))

            if "v3" in cvss and cvss["v3"].get("baseScore", 0) > 0:
                score_v3 = cvss["v3"].get("baseScore", 0)
                if score_v3:
                    cli_out_write(f"  CVSS v3: ", endline="", fg=Color.BRIGHT_BLUE)
                    cli_out_write(score_v3)
            if "v4" in cvss and cvss["v4"].get("baseScore", 0) > 0:
                score_v4 = cvss["v4"].get("baseScore", 0)
                if score_v4:
                    cli_out_write(f"  CVSS v4: ", endline="", fg=Color.BRIGHT_BLUE)
                    cli_out_write(score_v4)
            cli_out_write("")

    color_for_total = Color.BRIGHT_RED if total_vulns else Color.BRIGHT_GREEN

    cli_out_write(f"Total vulnerabilities found: {total_vulns}\n", fg=color_for_total)

    if total_vulns > 0:
        cli_out_write("\nSummary:\n", fg=Color.BRIGHT_WHITE)
        for line in summary_lines:
            cli_out_write(f"- {line}", fg=Color.BRIGHT_WHITE)

        cli_out_write("\nIf you are using packages from Conan Center, some vulnerabilities may have already been mitigated "
                      "through patches applied in the recipe.\nTo verify if a patch has been applied, check the recipe in Conan Center.\n",
                      fg=Color.BRIGHT_YELLOW)

    if total_vulns > 0 or "error" not in result:
        cli_out_write("\nVulnerability information provided by JFrog Catalog. Check "
                      "https://conan.io/audit/jfrogcuration for more information.\n",
                      fg=Color.BRIGHT_GREEN)
        cli_out_write("You can send questions and report issues about "
                      "the returned vulnerabilities to conan-research@jfrog.com.\n",
                      fg=Color.BRIGHT_GREEN)


def json_vuln_formatter(result):
    cli_out_write(json.dumps(result, indent=4))


def _render_vulns(vulns, template):
    from conan import __version__
    packages = {}
    for vuln in vulns:
        packages.setdefault(vuln["package"], vuln["status"])
    severities = {name: 0 for name in sorted(severity_order, key=severity_order.get, reverse=True)}
    for vuln in vulns:
        if vuln["status"] == "vulnerable":
            name = vuln["severity"].split(" - ")[-1]
            severities[name] = severities.get(name, 0) + 1
    stats = {
        "packages": len(packages),
        "vulnerable": sum(1 for s in packages.values() if s == "vulnerable"),
        "clean": sum(1 for s in packages.values() if s == "clean"),
        "errors": sum(1 for s in packages.values() if s == "error"),
        "vulnerabilities": sum(severities.values()),
        "severities": severities,
    }
    template = Template(template, autoescape=select_autoescape(['html', 'xml']))
    return template.render(vulns=vulns, version=__version__, stats=stats, **theme_context())


vuln_html = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Conan Audit Vulnerabilities Report</title>
  {{ conan_head }}
  <link rel="stylesheet" href="https://cdn.datatables.net/2.3.4/css/dataTables.dataTables.min.css">
  <style>
    .stat-bad { --cn-stat-color: var(--cn-bad-solid); }
    .stat-ok { --cn-stat-color: var(--cn-ok-solid); }
    .stat-warn { --cn-stat-color: var(--cn-warn-solid); }
    .stat-severities { display: flex; flex-wrap: wrap; align-content: center; gap: 6px; --cn-stat-color: var(--cn-violet-solid); }
    .stat-severities .cn-label { flex-basis: 100%; }
    #filters label.cn-switch { font-weight: 500; }
    #filters input[type="search"] { width: auto; flex: 1 1 200px; min-width: 160px; }
    #filter_summary { margin-left: auto; color: var(--cn-muted); }
    .table-card { padding: 6px 0 10px; margin-bottom: 8px; overflow: hidden; }
    #vuln_table { table-layout: fixed; width: 100%; margin: 0; }
    col[data-dt-column="0"] { width: 18%; }
    col[data-dt-column="1"] { width: 13%; }
    col[data-dt-column="2"] { width: auto; }
    #vuln_table thead th { padding: 11px 14px; background: var(--cn-surface-2); color: var(--cn-muted); font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; border-bottom: 1px solid var(--cn-border); }
    #vuln_table tbody > tr > * { box-shadow: none; border-top: 1px solid var(--cn-border); background: transparent; color: var(--cn-text); padding: 14px; vertical-align: top; white-space: normal; overflow-wrap: anywhere; }
    #vuln_table tbody > tr:hover > * { background: var(--cn-surface-2); }
    #vuln_table th.dt-type-numeric, #vuln_table td.dt-type-numeric { text-align: left; }
    #vuln_table th.dt-type-numeric .dt-column-header { flex-direction: row; }
    .dt-container .dt-layout-row { padding: 6px 14px; margin: 0; }
    .dt-container .dt-search input, .dt-container .dt-length select { padding: 5px 10px; border: 1px solid var(--cn-border-strong); border-radius: 8px; background: var(--cn-surface); color: var(--cn-text); font: inherit; outline: none; }
    .dt-container .dt-search input:focus, .dt-container .dt-length select:focus { border-color: var(--cn-accent); box-shadow: 0 0 0 3px var(--cn-ring); }
    .dt-container .dt-info { color: var(--cn-muted); }
    .dt-container .dt-paging .dt-paging-button { color: var(--cn-text) !important; border-radius: 8px; border: 1px solid transparent; }
    .dt-container .dt-paging .dt-paging-button:hover { background: var(--cn-surface-2) !important; border-color: var(--cn-border-strong) !important; color: var(--cn-accent) !important; }
    .dt-container .dt-paging .dt-paging-button.current, .dt-container .dt-paging .dt-paging-button.current:hover { background: var(--cn-accent-solid) !important; border-color: transparent !important; color: #fff !important; }
    .dt-container .dt-paging .dt-paging-button.disabled { opacity: .4; }
    table.dataTable thead > tr > th .dt-column-order:before, table.dataTable thead > tr > th .dt-column-order:after { color: var(--cn-muted); }
    .vuln-id { display: block; margin-top: 8px; font: 650 13px/1.4 var(--cn-mono); }
    .cvss { color: var(--cn-muted); font-size: 12px; }
    .cn-pkg { font-size: 13px; }
    .jfrog-research-summary { padding: 12px 14px; border-radius: 8px; margin-bottom: 14px; background: var(--cn-surface-2); border: 1px solid var(--cn-border); border-left: 3px solid var(--cn-ok-line); }
    .jfrog-research-details { margin-top: 8px; }
    .jfrog-research-details ul { margin: 4px 0 8px; }
    .reason-bad { color: var(--cn-bad); }
    .fix-chip { display: inline-block; margin: 0 4px 4px 0; padding: 1px 9px; border: 1px solid var(--cn-ok-line); border-radius: 999px; background: var(--cn-ok-bg); color: var(--cn-ok); font: 12px/1.6 var(--cn-mono); }
    .status-badge { display: inline-block; padding: 1px 10px; border-radius: 999px; border: 1px solid; font: 650 12px/1.6 var(--cn-sans); }
    .status-clean { background: var(--cn-ok-bg); border-color: var(--cn-ok-line); color: var(--cn-ok); }
    .status-error { background: var(--cn-warn-bg); border-color: var(--cn-warn-line); color: var(--cn-warn); }
    .withdrawn { display: inline-block; margin-bottom: 4px; }
  </style>
  <script
    src="https://code.jquery.com/jquery-3.7.1.min.js"
    integrity="sha256-/JqT3SQfawRcv/BIHPThkBvs0OEvtFFmqPF/lYI/Cxo="
    crossorigin="anonymous"></script>
  <script src="https://cdn.datatables.net/2.3.4/js/dataTables.min.js"></script>
  <script>
    $(document).ready(function(){
      const table = $('#vuln_table').DataTable({
        "columnDefs": [
          { "orderable": true, "targets": [0, 1] },
          { "orderable": false, "targets": [2] }
        ],
        "order": [[1, "desc"]],
        "autoWidth": false,
        "pageLength": 25,
        "lengthMenu": [10, 25, 50, 100, { "label": "All", "value": -1 }],
      });

      const parsePatterns = (value) => value.split(',')
        .map(pattern => pattern.trim().toLowerCase())
        .filter(pattern => pattern.length > 0);
      const matchesAny = (pkg, patterns) => patterns.some(pattern => pkg.includes(pattern));

      $.fn.dataTable.ext.search.push(function(settings, data, dataIndex) {
        if (settings.nTable.id !== 'vuln_table') return true;
        const row = table.row(dataIndex).node().dataset;
        const pkg = row.package.toLowerCase();
        // Packages that could not be checked are never hidden: their status is unknown
        if ($('#hide_clean').is(':checked') && row.status === 'clean') return false;
        const only = parsePatterns($('#show_only').val());
        if (only.length > 0 && !matchesAny(pkg, only)) return false;
        const hidden = parsePatterns($('#hide_pkgs').val());
        return !matchesAny(pkg, hidden);
      });

      const countPackages = (nodes) => new Set($(nodes).map((i, tr) => tr.dataset.package).get()).size;
      const countVulns = (nodes) => $(nodes).filter((i, tr) => tr.dataset.status === 'vulnerable').length;
      const plural = (n, singular, pluralForm) => `${n} ${n === 1 ? singular : pluralForm}`;

      function updateSummary() {
        const shown = table.rows({ search: 'applied' }).nodes();
        const all = table.rows().nodes();
        $('#filter_summary').text(
          `Showing ${countPackages(shown)} of ${plural(countPackages(all), 'package', 'packages')}` +
          ` \\u00b7 ${plural(countVulns(shown), 'vulnerability', 'vulnerabilities')}`);
      }

      $('#hide_clean').on('change', () => table.draw());
      $('#show_only, #hide_pkgs').on('input', () => table.draw());
      $('#reset_filters').on('click', function() {
        $('#hide_clean').prop('checked', false);
        $('#show_only, #hide_pkgs').val('');
        table.draw();
      });
      table.on('draw', updateSummary);
      updateSummary();
    });
  </script>
</head>
<body>
  <header class="cn-header">
    {{ conan_brand }}
    <span class="cn-sep"></span>
    <h2 class="cn-title">Audit</h2>
    <div class="cn-header-meta">
      <span class="cn-pill">{{ stats.packages }} package{{ '' if stats.packages == 1 else 's' }} scanned</span>
    </div>
    {{ conan_theme_toggle }}
  </header>
  <main class="cn-container">
    <h1 class="cn-h1">Vulnerabilities report</h1>
    <p class="cn-lead">{{ stats.vulnerabilities }} vulnerabilit{{ 'y' if stats.vulnerabilities == 1 else 'ies' }} found in {{ stats.vulnerable }} of {{ stats.packages }} package{{ '' if stats.packages == 1 else 's' }}</p>
    <div class="cn-stats">
      <div class="cn-card cn-stat"><span class="cn-stat-value">{{ stats.packages }}</span><span class="cn-label cn-stat-label">Packages scanned</span></div>
      <div class="cn-card cn-stat stat-bad"><span class="cn-stat-value">{{ stats.vulnerable }}</span><span class="cn-label cn-stat-label">With vulnerabilities</span></div>
      <div class="cn-card cn-stat stat-ok"><span class="cn-stat-value">{{ stats.clean }}</span><span class="cn-label cn-stat-label">Without vulnerabilities</span></div>
      {% if stats.errors %}
      <div class="cn-card cn-stat stat-warn"><span class="cn-stat-value">{{ stats.errors }}</span><span class="cn-label cn-stat-label">Not checked</span></div>
      {% endif %}
      {% if stats.vulnerabilities %}
      <div class="cn-card cn-stat stat-severities">
        <span class="cn-label cn-stat-label">Vulnerabilities by severity</span>
        {% for name, count in stats.severities.items() if count %}
        <span class="cn-sev cn-sev--{{ name | lower }}">{{ count }} {{ name }}</span>
        {% endfor %}
      </div>
      {% endif %}
    </div>
    <div id="filters" class="cn-toolbar">
      <label class="cn-switch">
        <input type="checkbox" id="hide_clean">
        Hide packages without vulnerabilities
      </label>
      <input type="search" class="cn-input" id="show_only" placeholder="Show only: zlib, openssl" title="Show only the packages matching any of these comma separated names" aria-label="Show only packages">
      <input type="search" class="cn-input" id="hide_pkgs" placeholder="Hide: gtest, fmt" title="Hide the packages matching any of these comma separated names" aria-label="Hide packages">
      <button type="button" class="cn-btn" id="reset_filters">Reset</button>
      <span id="filter_summary"></span>
    </div>
    <div class="cn-card table-card">
    <table id="vuln_table" class="cn-table">
      <colgroup>
        <col class="pkg-col">
        <col class="info-col">
        <col class="desc-col">
      </colgroup>
      <thead>
        <tr>
          <th>Package</th>
          <th>Info</th>
          <th>Description</th>
        </tr>
      </thead>
      <tbody>
      {% for vuln in vulns %}
        {% set parts = vuln.severity.split(' - ') %}
        {% set severity_id = parts[0] %}
        {% set severity_label = parts[1] if parts|length > 1 else parts[0] %}
        <tr data-package="{{ vuln.package }}" data-status="{{ vuln.status }}">
          <td class="cn-pkg">
            {% set pkg_name, _, pkg_version = vuln.package.partition('/') %}
            <b>{{ pkg_name }}</b>{% if pkg_version %}<span>/{{ pkg_version }}</span>{% endif %}
          </td>
          <td data-order="{{ vuln.severity_rank * 100 + (vuln.preferred_score or 0) }}">
            {% if vuln.status == 'clean' %}
              <span class="status-badge status-clean">No CVEs</span>
            {% elif vuln.status == 'error' %}
              <span class="status-badge status-error">Error</span>
            {% else %}
              {% if vuln.severity not in ['N/A', ''] %}
                <span class="cn-sev cn-sev--{{ severity_label | lower }}">{{ severity_label }} {% if vuln.preferred_score %}({{ vuln.preferred_score }}){% endif %}</span>
              {% else %}
                {{ vuln.severity }}
              {% endif %}
              <span class="vuln-id">
                {% if vuln.withdrawn %}
                    <span class="cn-pill cn-pill--violet withdrawn">[WITHDRAWN]</span><br>
                {% endif %}
                <b>{{ vuln.vuln_id }}</b>
              </span>
              <span class="cvss">
                {% if vuln.score_v3 %}CVSS <i>v3</i>: {{ vuln.score_v3 }}{% endif %}
                {% if vuln.score_v4 %}<br/>CVSS <i>v4</i>: {{ vuln.score_v4 }}{% endif %}
              </span>
            {% endif %}
          </td>
          <td>
            {% for research in vuln.advisories %}
                {% if research.shortDescription %}
                <div class="jfrog-research-summary">
                    <strong>Summary provided by JFrog Research <span class="cn-pill cn-pill--ok">{{ research.name }}</span></strong>
                    <div class="jfrog-research-details">
                        <b>Short description:</b> {{ research.shortDescription }}<br>
                        {% if research.severity %}
                            <b>Impact severity:</b> <span class="cn-sev cn-sev--{{ research.severity | lower }}">{{ research.severity }}</span><br>
                            {% if research.impactReasons %}
                                <b>Impact reasons:</b>
                                <ul>
                                {% for reason in research.impactReasons %}
                                    <li{% if not reason.isPositive %} class="reason-bad"{% endif %}>{{ reason.name }}</li>
                                {% endfor %}
                                </ul>
                            {% endif %}
                        {% endif %}
                        {% if vuln.provider_url %}
                            {% set expected_url = vuln.provider_url.rstrip('/') + '/ui/catalog/vulnerabilities/details/' + research.name %}
                            <b>More info available in:</b> <a href="{{ expected_url }}" target="_blank">{{ expected_url }}</a><br>
                        {% endif %}
                    </div>
                </div>
                {% endif %}
            {% endfor %}
            <strong>Description:</strong>
            <br>
            {{ vuln.description }}
            {% if vuln.publishedAt %}
                <br>
                <br>
                <strong>Published at:</strong> {{ vuln.publishedAt }}
            {% endif %}
            {% if vuln.fixVersions %}
                <div class="fix-versions-section">
                    <br>
                    <strong>Fixed in version(s):</strong>
                    <br>
                    {% for version in vuln.fixVersions %}
                        <span class="fix-chip">{{ version }}</span>
                    {% endfor %}
                </div>
            {% endif %}
            {% if vuln.references %}
              <br><strong>References:</strong>
              <ul>
                {% for ref in vuln.references %}
                  <li><a href="{{ ref }}" target="_blank">{{ ref }}</a></li>
                {% endfor %}
              </ul>
            {% endif %}
            {% if vuln.aliases %}
              <br><strong>Aliases:</strong> {{ ', '.join(vuln.aliases) }}
            {% endif %}
          </td>
        </tr>
      {% endfor %}
      </tbody>
    </table>
    </div>
    <div class="cn-footer">
      <p>Vulnerability information provided by JFrog Advanced Security. Please check <a href="https://jfrog.com/advanced-security/" target="_blank">https://jfrog.com/advanced-security/</a> for more information.</p>
      <p>You can send questions and report issues about the returned vulnerabilities to <a href="mailto:conan-research@jfrog.com">conan-research@jfrog.com</a>.</p>
    </div>
  </main>
  {{ conan_footer(version) }}
</body>
</html>
"""


def html_vuln_formatter(result):
    vulns = []
    for ref, pkg_info in result["data"].items():
        edges = pkg_info.get("vulnerabilities", {}).get("edges", [])
        if not edges:
            error = "error" in pkg_info
            description = pkg_info["error"].get("details", "") if error \
                else "No vulnerabilities found."
            vulns.append({
                "package": ref,
                "status": "error" if error else "clean",
                "vuln_id": None,
                "aliases": [],
                "severity": "N/A",
                "severity_rank": 0,
                "preferred_score": None,
                "description": description,
                "references": [],
                "withdrawn": False,
                "advisories": [],
                "provider_url": result.get("provider_url"),
                "fixVersions": [],
                "publishedAt": None
            })
        else:
            sorted_vulns = sorted(edges, key=lambda v: -severity_order.get(v["node"].get("severity", "Medium"), 2))
            for vuln in sorted_vulns:
                node = vuln["node"]
                name = node.get("name")
                sev = node.get("severity", "Medium")
                severity_rank = severity_order.get(sev, 2)
                sev = f"{severity_rank} - {sev}"
                cvss = node.get("cvss", {})
                preferred_score = cvss.get("preferredBaseScore")
                score_v3 = 0
                score_v4 = 0
                if "v3" in cvss and cvss["v3"].get("baseScore", 0) > 0:
                    score_v3 = cvss["v3"].get("baseScore", 0)
                if "v4" in cvss and cvss["v4"].get("baseScore", 0) > 0:
                    score_v4 = cvss["v4"].get("baseScore", 0)
                aliases = node.get("aliases", [])
                references = node.get("references", [])
                desc = node.get("description", "")
                withdrawn = node.get("withdrawn", False)
                advisories = node.get("advisories", [])
                jfrog_advisories = [adv for adv in advisories
                                    if adv.get("name", "").startswith("JFSA-")]
                fix_versions = [fix['version']
                                for fix_edge in node.get("vulnerablePackages", {}).get("edges", [])
                                for fix in fix_edge['node'].get("fixVersions", [])]
                vulns.append({
                    "package": ref,
                    "status": "vulnerable",
                    "vuln_id": name,
                    "aliases": aliases,
                    "severity": sev,
                    "severity_rank": severity_rank,
                    "preferred_score": preferred_score,
                    "score_v3": score_v3,
                    "score_v4": score_v4,
                    "description": desc,
                    "references": references,
                    "withdrawn": withdrawn,
                    "advisories": jfrog_advisories,
                    "provider_url": result.get("provider_url"),
                    "fixVersions": fix_versions,
                    "publishedAt": node.get("publishedAt")
                })

    cli_out_write(_render_vulns(vulns, vuln_html))
