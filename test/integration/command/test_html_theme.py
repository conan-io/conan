import os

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
def test_html_reports_include_the_theme(client, command):
    client.run(f"{command} --format=html")
    assert "--cn-accent:" in client.stdout


def test_user_templates_can_use_the_shared_theme(client):
    folder = os.path.join(client.cache_folder, "templates")
    client.save({"graph.html": "{{ conan_head }}{{ conan_brand }}{{ conan_theme_toggle }}"
                               "{{ conan_footer(version) }}"}, path=folder)
    client.run("graph info consumer --format=html")
    out = client.stdout
    for part in ("--cn-accent:", 'class="cn-brand"', 'class="cn-theme', 'class="cn-footer'):
        assert part in out
    assert "&lt;" not in out
