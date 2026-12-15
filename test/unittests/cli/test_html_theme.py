import re

import pytest

from conan.cli.formatters.audit.vulnerabilities import vuln_html
from conan.cli.formatters.graph.build_order_html import build_order_html
from conan.cli.formatters.graph.info_graph_html import graph_info_html
from conan.cli.formatters.html_theme import THEME_CSS, theme_context
from conan.cli.formatters.list.search_table_html import list_packages_html_template
from conan.cli.formatters.report.diff_html import diff_html

TEMPLATES = {"graph info": graph_info_html, "build order": build_order_html, "audit": vuln_html,
             "list": list_packages_html_template, "report diff": diff_html}


def _tokens(text):
    return set(re.findall(r"--cn-[a-z0-9-]+", text))


def test_dark_theme_only_overrides_defined_tokens():
    light, dark = THEME_CSS.split('html[data-theme="dark"]', 1)
    dark = dark.split("}", 1)[0]
    assert _tokens(dark)
    assert _tokens(dark) <= _tokens(light)


@pytest.mark.parametrize("report", TEMPLATES)
def test_templates_only_use_defined_tokens(report):
    used = set(re.findall(r"var\((--cn-[a-z0-9-]+)\)", TEMPLATES[report]))
    assert used
    assert used <= _tokens(THEME_CSS)


@pytest.mark.parametrize("report, hosts", [("graph info", {"cdnjs.cloudflare.com"}),
                                           ("audit", {"cdn.datatables.net", "code.jquery.com"}),
                                           ("build order", set()), ("list", set()),
                                           ("report diff", set())])
def test_templates_only_load_the_expected_external_resources(report, hosts):
    loaded = re.findall(r'<(?:script|link)\b[^>]*?\b(?:src|href)="https?://([^/"]+)', TEMPLATES[report])
    loaded += re.findall(r'url\(\s*["\']?https?://([^/"\')]+)', TEMPLATES[report])
    assert set(loaded) == hosts


def test_theme_and_templates_are_ascii_only():
    context = theme_context()
    snippets = [str(value) for value in context.values() if not callable(value)]
    snippets.append(str(context["conan_footer"]("1.0")))
    for text in snippets + list(TEMPLATES.values()):
        text.encode("ascii")


def test_theme_footer_escapes_the_version():
    footer = str(theme_context()["conan_footer"]("<b>2.0</b>"))
    assert "&lt;b&gt;2.0&lt;/b&gt;" in footer
    assert "<b>2.0</b>" not in footer
