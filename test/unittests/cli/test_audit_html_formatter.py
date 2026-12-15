import re

from conan.cli.formatters.audit.vulnerabilities import html_vuln_formatter


def _vuln(name, severity, score):
    return {"node": {"name": name, "severity": severity, "description": f"{name} description",
                     "cvss": {"preferredBaseScore": score}}}


_RESULT = {
    "provider_url": "https://fakeurl/",
    "data": {
        "clean/1.0": {"vulnerabilities": {"edges": []}},
        "broken/1.0": {"error": {"details": "Package not found in the catalog"}},
        "low/1.0": {"vulnerabilities": {"edges": [_vuln("CVE-1", "Low", 2.1)]}},
        "critical/1.0": {"vulnerabilities": {"edges": [_vuln("CVE-2", "Medium", 5.0),
                                                       _vuln("CVE-3", "Critical", 9.8)]}},
    }
}


def _rows(html):
    rows = re.findall(r'<tr data-package="([^"]+)" data-status="([^"]+)">\s*<td[^>]*>.*?</td>\s*'
                      r'<td data-order="([^"]+)">', html, re.DOTALL)
    return [(package, status, float(order)) for package, status, order in rows]


def test_html_formatter_filter_controls(capsys):
    html_vuln_formatter(_RESULT)
    html = capsys.readouterr().out
    for control in ("hide_clean", "show_only", "hide_pkgs", "reset_filters", "filter_summary"):
        assert f'id="{control}"' in html


def test_html_formatter_rows_status_and_sort_key(capsys):
    html_vuln_formatter(_RESULT)
    rows = _rows(capsys.readouterr().out)

    # The sort key is the severity rank (x100) plus the score, and 0 for packages without
    # vulnerabilities: sorting descending never lists them above a real finding.
    # The status is what the "hide packages without vulnerabilities" filter relies on, packages
    # that could not be checked have their own status so they are never hidden as if they were clean
    assert rows == [
        ("clean/1.0", "clean", 0),
        ("broken/1.0", "error", 0),
        ("low/1.0", "vulnerable", 102.1),
        ("critical/1.0", "vulnerable", 409.8),
        ("critical/1.0", "vulnerable", 205.0),
    ]


def test_html_formatter_uses_shared_theme(capsys):
    html_vuln_formatter(_RESULT)
    html = capsys.readouterr().out
    assert '<header class="cn-header">' in html
    assert "cn-theme" in html
    assert 'class="cn-sev cn-sev--critical"' in html
    html.encode("ascii")
