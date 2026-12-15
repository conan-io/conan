import re

import pytest

from conan.cli.formatters.audit.vulnerabilities import vuln_html
from conan.cli.formatters.graph.build_order_html import build_order_html
from conan.cli.formatters.graph.info_graph_html import graph_info_html
from conan.cli.formatters.html_theme import THEME_CSS, theme_context
from conan.cli.formatters.list.search_table_html import list_packages_html_template
from conan.cli.formatters.report.diff_html import diff_html


def _tokens(text):
    return set(re.findall(r"--cn-[a-z0-9-]+", text))


def test_theme_context_variables():
    context = theme_context()
    assert set(context) == {"conan_head", "conan_brand", "conan_theme_toggle", "conan_footer"}
    head = str(context["conan_head"])
    assert "--cn-accent" in head
    assert 'data-theme' in head
    assert 'class="cn-logo"' in str(context["conan_brand"])
    assert "cn-theme" in str(context["conan_theme_toggle"])


def test_theme_footer_escapes_the_version():
    footer = str(theme_context()["conan_footer"]("<b>2.0</b>"))
    assert "&lt;b&gt;2.0&lt;/b&gt;" in footer
    assert "<b>2.0</b>" not in footer


def test_theme_is_ascii_only():
    for value in theme_context().values():
        if not callable(value):
            str(value).encode("ascii")
    str(theme_context()["conan_footer"]("1.0")).encode("ascii")


def test_dark_theme_only_overrides_defined_tokens():
    light, dark = THEME_CSS.split('html[data-theme="dark"]', 1)
    dark = dark.split("}", 1)[0]
    assert _tokens(dark)
    assert _tokens(dark) <= _tokens(light)


@pytest.mark.parametrize("template", [graph_info_html, build_order_html, vuln_html,
                                      list_packages_html_template, diff_html])
def test_templates_only_use_defined_tokens(template):
    used = set(re.findall(r"var\((--cn-[a-z0-9-]+)\)", template))
    assert used
    assert used <= _tokens(THEME_CSS)


@pytest.mark.parametrize("template", [graph_info_html, build_order_html, vuln_html,
                                      list_packages_html_template, diff_html])
def test_templates_use_the_shared_header(template):
    for variable in ("conan_head", "conan_brand", "conan_theme_toggle"):
        assert "{{ %s }}" % variable in template


def test_header_wraps_on_narrow_screens():
    narrow = THEME_CSS.split("@media (max-width: 640px)", 1)[1].split("@media print", 1)[0]
    assert ".cn-header {" in narrow
    assert "flex-wrap: wrap" in narrow
    assert ".cn-header-meta {" in narrow
    assert " height: 56px" not in THEME_CSS


def test_graph_info_theme_change_keeps_the_graph_state():
    assert 'addEventListener("conan-theme", recolor)' in graph_info_html
    assert graph_info_html.count("network.setData(") == 1
