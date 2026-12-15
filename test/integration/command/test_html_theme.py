import os
from html.parser import HTMLParser

import pytest

from conan.test.utils.tools import TestClient, GenConanfile


@pytest.fixture(scope="module")
def client():
    c = TestClient()
    c.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
            "consumer/conanfile.py": GenConanfile("consumer", "1.0").with_requires("dep/1.0")})
    c.run("create dep")
    return c


@pytest.mark.parametrize("command", ["graph info consumer",
                                     "graph build-order consumer --build=missing",
                                     "list dep/1.0#latest"])
def test_html_reports_share_the_theme(client, command):
    client.run(f"{command} --format=html")
    html = client.stdout
    assert '<header class="cn-header">' in html
    assert "--cn-accent" in html
    assert "cn-theme" in html
    assert "bootstrap" not in html.lower()
    html.encode("ascii")


@pytest.mark.parametrize("command", ["graph info consumer",
                                     "graph build-order consumer --build=missing",
                                     "list dep/1.0#latest"])
def test_html_reports_have_no_stray_attributes(client, command):
    class Attributes(HTMLParser):
        names = set()

        def handle_starttag(self, tag, attrs):
            self.names.update(name for name, _ in attrs)

    client.run(f"{command} --format=html")
    parser = Attributes()
    parser.feed(client.stdout)
    assert "none" not in parser.names


def test_user_templates_can_use_the_shared_theme(client):
    folder = os.path.join(client.cache_folder, "templates")
    client.save({"graph.html": "{{ conan_head }}{{ conan_brand }}{{ conan_footer(version) }}",
                 "list_packages.html": "{{ conan_theme_toggle }}"}, path=folder)
    client.run("graph info consumer --format=html")
    assert "--cn-accent" in client.stdout
    assert 'class="cn-brand"' in client.stdout
    assert 'class="cn-footer' in client.stdout
    client.run("list dep/1.0#latest --format=html")
    assert "cn-theme" in client.stdout
