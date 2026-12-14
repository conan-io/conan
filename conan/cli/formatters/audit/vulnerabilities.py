import json

from jinja2 import select_autoescape, Template

from conan.api.output import cli_out_write, Color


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
    return template.render(vulns=vulns, version=__version__, stats=stats)


vuln_html = """
<!DOCTYPE html>
<html lang="en" class="dark">
<head>
  <meta charset="UTF-8">
  <title>Conan Audit Vulnerabilities Report</title>
  <link rel="stylesheet" href="https://cdn.datatables.net/2.3.4/css/dataTables.dataTables.min.css">
  <style>
    :root { --bg: #0d1117; --panel: #161b22; --panel-2: #1c2128; --border: #30363d; --border-soft: #21262d; --text: #e6edf3; --muted: #8b949e; --accent: #6366f1; --link: #58a6ff; }
    body { margin: 0; padding: 0; font: 14px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }
    .container { box-sizing: border-box; width: 95%; max-width: 1500px; margin: 32px auto; padding: 28px; background: var(--panel); border: 1px solid var(--border); border-radius: 12px; box-shadow: 0 8px 30px rgba(0,0,0,0.35); }
    .report-header { display: flex; align-items: center; gap: 16px; margin-bottom: 24px; }
    .report-header svg { height: 46px; flex: none; }
    h1 { margin: 0; font-size: 24px; font-weight: 650; letter-spacing: -0.01em; }
    .subtitle { margin: 2px 0 0; color: var(--muted); }
    .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 20px; }
    .stat { padding: 12px 16px; background: var(--bg); border: 1px solid var(--border-soft); border-left: 4px solid var(--muted); border-radius: 8px; }
    .stat-value { display: block; font-size: 26px; font-weight: 650; line-height: 1.2; }
    .stat-label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .05em; }
    .stat-bad { border-left-color: #f85149; }
    .stat-ok { border-left-color: #3fb950; }
    .stat-warn { border-left-color: #d29922; }
    .stat-total { border-left-color: var(--accent); }
    .stat-severities { display: flex; flex-wrap: wrap; align-content: center; gap: 6px; border-left-color: #8957e5; }
    .stat-severities .stat-label { flex-basis: 100%; }
    table { width: 100%; border-collapse: collapse; margin-bottom: 20px; table-layout: fixed; }
    col[data-dt-column="0"] { width: 18%; }
    col[data-dt-column="1"] { width: 13%; }
    col[data-dt-column="2"] { width: auto; }
    #vuln_table thead th { padding: 12px; text-align: left; background: var(--bg); color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .05em; border-bottom: 1px solid var(--border); }
    #vuln_table tbody > tr > * { box-shadow: none; border-top: 1px solid var(--border-soft); background: transparent; color: var(--text); }
    #vuln_table tbody > tr:hover > * { background: var(--panel-2); }
    td { padding: 14px 12px; vertical-align: top; white-space: normal; word-wrap: break-word; overflow-wrap: break-word; word-break: break-word; }
    .pkg { font: 13px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
    .pkg-name { font-weight: 650; }
    .pkg-version { color: var(--muted); }
    .severity-badge { padding: 2px 8px; border-radius: 999px; color: #fff; font-weight: 650; font-size: 12px; display: inline-block; }
    .severity-Critical { background: #da3633; animation: pulse 2s infinite; }
    @keyframes pulse { 0% { box-shadow: 0 0 0 0 rgba(218,54,51,0.6); } 70% { box-shadow: 0 0 0 10px rgba(218,54,51,0); } 100% { box-shadow: 0 0 0 0 rgba(218,54,51,0); } }
    .severity-High { background: #d9731a; }
    .severity-Medium { background: #e3b341; color: #1c1c1c; }
    .severity-Low { background: #2f81f7; }
    .vuln-id { display: block; margin-top: 8px; font-size: 13px; }
    .cvss { color: var(--muted); font-size: 12px; }
    .footer { text-align: center; color: var(--muted); font-size: 12px; margin-top: 8px; }
    .footer p { margin: 4px 0; }
    a { color: var(--link); text-decoration: none; }
    a:hover { text-decoration: underline; }
    .jfrog-research-summary { padding: 12px 14px; border-radius: 8px; margin-bottom: 14px; background: var(--bg); border: 1px solid var(--border-soft); border-left: 3px solid #3fb950; }
    .jfrog-research-details { margin-top: 8px; }
    .jfrog-research-details ul { margin: 4px 0 8px; }
    .fix-chip { padding: 1px 8px; margin-right: 4px; border: 1px solid #238636; border-radius: 999px; background: rgba(46,160,67,0.15); color: #7ee787; font: 12px ui-monospace, Menlo, Consolas, monospace; display: inline-block; }
    #vuln_table th.dt-type-numeric, #vuln_table td.dt-type-numeric { text-align: left; }
    #vuln_table th.dt-type-numeric .dt-column-header { flex-direction: row; }
    .status-badge { padding: 2px 8px; border-radius: 999px; font-weight: 650; font-size: 12px; display: inline-block; }
    .status-clean { background: rgba(46,160,67,0.2); color: #7ee787; border: 1px solid #238636; }
    .status-error { background: rgba(210,153,34,0.2); color: #e3b341; border: 1px solid #9e6a03; }
    #filters { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 20px; margin-bottom: 20px; padding: 12px 16px; background: var(--bg); border: 1px solid var(--border-soft); border-radius: 8px; }
    #filters label.switch { display: inline-flex; align-items: center; gap: 8px; cursor: pointer; user-select: none; }
    #filters input[type="checkbox"] { appearance: none; position: relative; width: 32px; height: 18px; margin: 0; border-radius: 9px; background: #484f58; cursor: pointer; flex: none; transition: background .15s; }
    #filters input[type="checkbox"]::after { content: ""; position: absolute; top: 2px; left: 2px; width: 14px; height: 14px; border-radius: 50%; background: #fff; transition: transform .15s; }
    #filters input[type="checkbox"]:checked { background: var(--accent); }
    #filters input[type="checkbox"]:checked::after { transform: translateX(14px); }
    #filters input[type="search"], .dt-container input, .dt-container select { padding: 6px 10px; border: 1px solid var(--border); border-radius: 6px; background: var(--panel); color: var(--text); font: inherit; outline: none; }
    #filters input[type="search"] { flex: 1 1 200px; min-width: 160px; }
    #filters input[type="search"]:focus, .dt-container input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(99,102,241,0.3); }
    #filters button { padding: 6px 14px; border: 1px solid var(--border); border-radius: 6px; background: var(--panel-2); color: var(--text); font: inherit; cursor: pointer; }
    #filters button:hover { border-color: var(--accent); color: #a5b4fc; }
    #filter_summary { margin-left: auto; color: var(--muted); }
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
          ` · ${plural(countVulns(shown), 'vulnerability', 'vulnerabilities')}`);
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
  <div class="container">
    <div class="report-header">
      <svg viewBox="368 0 266 264" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <path d="M501 263.003L369.331 189.647L369 73.1022L500.602 146.459L500.934 263.003H501Z" fill="url(#conan-logo-gradient)"/>
        <path d="M500.67 146.458L369.068 73.1021L501.067 0L632.67 73.3562L500.67 146.458Z" fill="#86C7F7"/>
        <path d="M500.669 146.459L501 263.004L564.383 227.945V111.147L500.669 146.459Z" fill="#A9DCFC"/>
        <path d="M633 189.964L632.669 73.3563L569.285 108.478V225.213L633 189.964Z" fill="#A9DCFC"/>
        <path d="M569.285 108.479L564.384 111.146V227.944L569.285 225.213V108.479Z" fill="url(#conan-logo-gradient)"/>
        <defs><linearGradient id="conan-logo-gradient"><stop stop-color="#0086FD"/><stop offset="1" stop-color="#21AFFF"/></linearGradient></defs>
      </svg>
      <div>
        <h1>Conan Audit Vulnerabilities Report</h1>
        <p class="subtitle">{{ stats.vulnerabilities }} vulnerabilit{{ 'y' if stats.vulnerabilities == 1 else 'ies' }} found in {{ stats.vulnerable }} of {{ stats.packages }} package{{ '' if stats.packages == 1 else 's' }}</p>
      </div>
    </div>
    <div class="stats">
      <div class="stat stat-total"><span class="stat-value">{{ stats.packages }}</span><span class="stat-label">Packages scanned</span></div>
      <div class="stat stat-bad"><span class="stat-value">{{ stats.vulnerable }}</span><span class="stat-label">With vulnerabilities</span></div>
      <div class="stat stat-ok"><span class="stat-value">{{ stats.clean }}</span><span class="stat-label">Without vulnerabilities</span></div>
      {% if stats.errors %}
      <div class="stat stat-warn"><span class="stat-value">{{ stats.errors }}</span><span class="stat-label">Not checked</span></div>
      {% endif %}
      {% if stats.vulnerabilities %}
      <div class="stat stat-severities">
        <span class="stat-label">Vulnerabilities by severity</span>
        {% for name, count in stats.severities.items() if count %}
        <span class="severity-badge severity-{{ name }}">{{ count }} {{ name }}</span>
        {% endfor %}
      </div>
      {% endif %}
    </div>
    <div id="filters">
      <label class="switch">
        <input type="checkbox" id="hide_clean">
        Hide packages without vulnerabilities
      </label>
      <input type="search" id="show_only" placeholder="Show only: zlib, openssl" title="Show only the packages matching any of these comma separated names" aria-label="Show only packages">
      <input type="search" id="hide_pkgs" placeholder="Hide: gtest, fmt" title="Hide the packages matching any of these comma separated names" aria-label="Hide packages">
      <button type="button" id="reset_filters">Reset</button>
      <span id="filter_summary"></span>
    </div>
    <table id="vuln_table" class="stripe">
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
          <td class="pkg">
            {% set pkg_name, _, pkg_version = vuln.package.partition('/') %}
            <span class="pkg-name">{{ pkg_name }}</span>{% if pkg_version %}<span class="pkg-version">/{{ pkg_version }}</span>{% endif %}
          </td>
          <td data-order="{{ vuln.severity_rank * 100 + (vuln.preferred_score or 0) }}">
            {% if vuln.status == 'clean' %}
              <span class="status-badge status-clean">No CVEs</span>
            {% elif vuln.status == 'error' %}
              <span class="status-badge status-error">Error</span>
            {% else %}
              {% if vuln.severity not in ['N/A', ''] %}
                <span class="severity-badge severity-{{ severity_label }}">{{ severity_label }} {% if vuln.preferred_score %}({{ vuln.preferred_score }}){% endif %}</span>
              {% else %}
                {{ vuln.severity }}
              {% endif %}
              <span class="vuln-id">
                {% if vuln.withdrawn %}
                    <span style="color: #00ced1; font-weight: bold;">[WITHDRAWN]</span><br>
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
                    <strong>Summary provided by JFrog Research <span style="color: green">({{ research.name }})</span></strong>
                    <div class="jfrog-research-details">
                        <b>Short description:</b> {{ research.shortDescription }}<br>
                        {% if research.severity %}
                            <b>Impact severity:</b> <span class="severity-badge severity-{{ research.severity }}">{{ research.severity }}</span><br>
                            {% if research.impactReasons %}
                                <b>Impact reasons:</b>
                                <ul>
                                {% for reason in research.impactReasons %}
                                    <li style="color: {{ 'inherit' if reason.isPositive else 'red' }};">{{ reason.name }}</li>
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
    <div class="footer">
      <p>Vulnerability information provided by JFrog Advanced Security. Please check <a href="https://jfrog.com/advanced-security/" target="_blank">https://jfrog.com/advanced-security/</a> for more information.</p>
      <p>You can send questions and report issues about the returned vulnerabilities to <a href="mailto:conan-research@jfrog.com">conan-research@jfrog.com</a>.</p>
      <p>Conan version: {{ version }}</p>
    </div>
  </div>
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
