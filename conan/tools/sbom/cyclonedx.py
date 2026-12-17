import json
import os

from conan import conan_version
from conan.internal.paths import (CONAN_METADATA_SUBFOLDER, CONAN_ANNOTATIONS_SUBFOLDER,
                                  CYCLONEDX_EXTRA_INFO_FILE)
from conan.internal.util.files import load


def cyclonedx_1_4(conanfile, name=None, add_build=False, add_tests=False, extra_info=None,
                  **kwargs):
    """
    (Preview) Generate cyclone 1.4 SBOM with JSON format

    Creates a CycloneDX 1.4 Software Bill of Materials (SBOM) from a given dependency graph.

    :param conanfile: The conanfile instance.
    :param name: Custom name for the metadata field.
    :param add_build: Include build dependencies.
    :param add_tests: Include test dependencies.
    :param extra_info: Extra CycloneDX component fields, keyed by ``name``,
        ``name/version``, ``name/version@user/channel``, ``purl`` or ``bom-ref``.
    :param kwargs: Additional keyword arguments.
    :return: The generated CycloneDX 1.4 document as a dict.

    Example usage::

        cyclonedx_1_4(conanfile, name="custom_name", add_build=True, add_tests=True, **kwargs)
    """
    import uuid
    import time
    from datetime import datetime, timezone
    graph = conanfile.subgraph
    extra_info = extra_info or {}

    has_special_root_node = not (getattr(graph.root.ref, "name", False)
                                 and getattr(graph.root.ref, "version", False)
                                 and getattr(graph.root.ref, "revision", False))
    special_id = str(uuid.uuid4())

    name_default = getattr(graph.root.ref, "name", False) or "conan-sbom"
    name_default += f"/{graph.root.ref.version}" if getattr(graph.root.ref, "version", False) else ""

    nodes = [node for node in graph.nodes if should_add_node(node, add_build, add_tests)]
    if has_special_root_node:
        nodes = nodes[1:]
    # visible=False can repeat a recipe. bom-ref includes package_id, so this keeps one node per binary.
    # Same bom-ref merges dependsOn, whatever the package type.
    depends_on_by_ref = _depends_on_by_ref(nodes, add_build, add_tests)
    nodes = list({_calculate_bomref(node): node for node in nodes}.values())
    annotation_deps = _annotation_deps_by_ref(nodes)

    dependencies = []
    if has_special_root_node:
        deps = {"ref": special_id,
                "dependsOn": [_calculate_bomref(d.dst) for d in graph.root.edges
                              if should_add_node(d.dst, add_build, add_tests)]}
        dependencies.append(deps)
    for c in nodes:
        deps = {"ref": _calculate_bomref(c)}
        depends_on = depends_on_by_ref[_calculate_bomref(c)]
        if depends_on:
            deps["dependsOn"] = depends_on
        dependencies.append(deps)
    dependencies.extend({"ref": dep["bom-ref"]} for dep in annotation_deps)

    sbom_cyclonedx_1_4 = {
        **({"components": [{
            "author": node.conanfile.author or "Unknown",
            "bom-ref": _calculate_bomref(node),
            **({"description": node.conanfile.description} if node.conanfile.description else {}),
            **({"externalReferences": [{
                "type": "website",
                "url": node.conanfile.homepage
            }]} if node.conanfile.homepage else {}),
            **({"licenses": _calculate_licenses(node)} if node.conanfile.license else {}),
            "name": node.name,
            "purl": f"pkg:conan/{node.name}@{node.ref.version}",
            "type": "application" if node.conanfile.package_type == "application" else "library",
            "version": str(node.ref.version),
            **_component_extra_info(extra_info, node),
        } for node in nodes] + annotation_deps} if nodes else {}),
        **({"dependencies": dependencies} if dependencies else {}),
        "metadata": {
            "component": {
                "author": conanfile.author or "Unknown",
                "bom-ref": special_id if has_special_root_node else _calculate_bomref(graph.root),
                "name": name if name else name_default,
                "type": "application" if conanfile.package_type == "application" else "library",
            },
            "timestamp": f"{datetime.fromtimestamp(time.time(), tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
            "tools": [{
                "externalReferences": [{
                    "type": "website",
                    "url": "https://github.com/conan-io/conan"
                }],
                "name": "Conan-io"
            }],
        },
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "bomFormat": "CycloneDX",
        "specVersion": "1.4",
        "version": 1,
    }
    return sbom_cyclonedx_1_4


def cyclonedx_1_6(conanfile, name=None, add_build=False, add_tests=False, extra_info=None,
                  **kwargs):
    """
    (Preview) Generate cyclone 1.6 SBOM with JSON format

    Creates a CycloneDX 1.6 Software Bill of Materials (SBOM) from a given dependency graph.

    :param conanfile: The conanfile instance.
    :param name: Custom name for the metadata field.
    :param add_build: Include build dependencies.
    :param add_tests: Include test dependencies.
    :param extra_info: Extra CycloneDX component fields, keyed by ``name``,
        ``name/version``, ``name/version@user/channel``, ``purl`` or ``bom-ref``.
    :param kwargs: Additional keyword arguments.
    :return: The generated CycloneDX 1.6 document as a dict.

    Example usage::

        cyclonedx_1_6(conanfile, name="custom_name", add_build=True, add_tests=True, **kwargs)
    """
    import uuid
    import time
    from datetime import datetime, timezone
    graph = conanfile.subgraph
    extra_info = extra_info or {}

    has_special_root_node = not (getattr(graph.root.ref, "name", False)
                                 and getattr(graph.root.ref, "version", False)
                                 and getattr(graph.root.ref, "revision", False))
    special_id = str(uuid.uuid4())

    name_default = getattr(graph.root.ref, "name", False) or "conan-sbom"
    name_default += f"/{graph.root.ref.version}" if getattr(graph.root.ref, "version", False) else ""

    nodes = [node for node in graph.nodes if should_add_node(node, add_build, add_tests)]
    if has_special_root_node:
        nodes = nodes[1:]
    # visible=False can repeat a recipe. bom-ref includes package_id, so this keeps one node per binary.
    # Same bom-ref merges dependsOn, whatever the package type.
    depends_on_by_ref = _depends_on_by_ref(nodes, add_build, add_tests)
    nodes = list({_calculate_bomref(node): node for node in nodes}.values())
    annotation_deps = _annotation_deps_by_ref(nodes)

    dependencies = []
    if has_special_root_node:
        deps = {"ref": special_id,
                "dependsOn": [_calculate_bomref(d.dst)
                              for d in graph.root.edges
                              if should_add_node(d.dst, add_build, add_tests)]}
        dependencies.append(deps)
    for c in nodes:
        deps = {"ref": _calculate_bomref(c)}
        depends_on = depends_on_by_ref[_calculate_bomref(c)]
        if depends_on:
            deps["dependsOn"] = depends_on
        dependencies.append(deps)
    dependencies.extend({"ref": dep["bom-ref"]} for dep in annotation_deps)

    sbom_cyclonedx_1_6 = {
        **({"components": [{
            **({"authors": [{"name": node.conanfile.author}]} if node.conanfile.author else {}),
            "bom-ref": _calculate_bomref(node),
            **({"description": node.conanfile.description} if node.conanfile.description else {}),
            **({"externalReferences": [{
                "type": "website",
                "url": node.conanfile.homepage
            }]} if node.conanfile.homepage else {}),
            **({"licenses": _calculate_licenses(node)} if node.conanfile.license else {}),
            "name": node.name,
            "purl": f"pkg:conan/{node.name}@{node.ref.version}",
            "type": "application" if node.conanfile.package_type == "application" else "library",
            "version": str(node.ref.version),
            **_component_extra_info(extra_info, node),
        } for node in nodes] + annotation_deps} if nodes else {}),
        **({"dependencies": dependencies} if dependencies else {}),
        "metadata": {
            "component": {
                **({"authors": [{"name": conanfile.author}]} if conanfile.author else {}),
                "bom-ref": special_id if has_special_root_node else _calculate_bomref(graph.root),
                "name": name if name else name_default,
                "type": "application" if conanfile.package_type == "application" else "library",
            },
            "timestamp": f"{datetime.fromtimestamp(time.time(), tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
            "tools": {
                "components": [{
                    "type": "application",
                    "name": "Conan-io",
                    "version": str(conan_version),
                }]
            },
        },
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
    }
    return sbom_cyclonedx_1_6


_SPDX_OPERATORS = ("AND", "OR", "WITH", "and", "or", "with")


def _is_expr(license_value):
    """ An SPDX expression has at least one operator (case-sensitive, all upper or all lower),
    and everything else in it is a known SPDX license id (optionally with a ``+`` suffix) or a
    LicenseRef. The exception after WITH is not checked, as there is no list of exceptions.
    """
    from conan.tools.sbom.spdx_licenses import NORMALIZED_VALID_SPDX_LICENSES

    tokens = license_value.replace("(", " ").replace(")", " ").split()
    if not any(t in _SPDX_OPERATORS for t in tokens):
        return False
    for i, token in enumerate(tokens):
        if token in _SPDX_OPERATORS or (i and tokens[i - 1] in ("WITH", "with")):
            continue
        if not (token.startswith(("LicenseRef-", "DocumentRef-"))
                or token.rstrip("+").lower() in NORMALIZED_VALID_SPDX_LICENSES):
            return False
    return True


def _calculate_licenses(component):
    from conan.tools.sbom.spdx_licenses import NORMALIZED_VALID_SPDX_LICENSES

    licenses = component.conanfile.license
    if isinstance(licenses, str):
        licenses = [licenses]

    result = []
    for lic in licenses:
        if lic.lower() in NORMALIZED_VALID_SPDX_LICENSES:
            field = "id"
        elif _is_expr(lic):
            field = "expression"
        else:
            field = "name"
        result.append({field: lic} if field == "expression" else {"license": {field: lic}})
    # CycloneDX 1.6 licenseChoice is either a list of SPDX/named licenses or
    # exactly one SPDX expression. Any expression forces that single expression.
    if len(result) > 1 and any("expression" in lic for lic in result):
        expression = " AND ".join(f"({lic})" for lic in licenses)
        component.conanfile.output.warning(
            f"Licenses were joined as '{expression}'. "
            "The AND relationship is an assumption.", warn_tag="risk")
        return [{"expression": expression}]
    return result


def _match_keys(node):
    purl = f"pkg:conan/{node.name}@{node.ref.version}"
    return (node.name, f"{node.name}/{node.ref.version}", str(node.ref),
            purl, _calculate_bomref(node))


def _annotations(node):
    metadata_folder = node.conanfile.recipe_metadata_folder  # None for platform_requires
    if not metadata_folder:
        return {}
    path = os.path.join(metadata_folder, CONAN_METADATA_SUBFOLDER, CONAN_ANNOTATIONS_SUBFOLDER,
                        CYCLONEDX_EXTRA_INFO_FILE)
    if not os.path.isfile(path):
        return {}
    return json.loads(load(path))


def _annotation_extra_info(node):
    return _annotations(node).get("extra_info", {})


def _annotation_deps(node):
    return [{"type": "library",
             "bom-ref": dep.get("purl") or f"pkg:generic/{dep['name']}@{dep['version']}",
             **dep} for dep in _annotations(node).get("dependencies", [])]


def _annotation_deps_by_ref(nodes):
    return list({dep["bom-ref"]: dep for node in nodes for dep in _annotation_deps(node)}.values())


def _component_extra_info(extra_info, node):
    result = _annotation_extra_info(node)
    for key in _match_keys(node):
        result.update(extra_info.get(key, {}))
    return result


def _calculate_bomref(component):
    user = f"&user={component.ref.user}" if component.ref.user else ""
    channel = f"&channel={component.ref.channel}" if component.ref.channel else ""
    package_id = f"&package_id={component.package_id}" if component.package_id else ""
    return (f"pkg:conan/{component.name}@{component.ref.version}"
            f"?rrev={component.ref.revision}{package_id}{user}{channel}")


def should_add_node(node, add_build, add_tests):
    return (node.context == "host" or add_build) and (not node.test or add_tests)


def _depends_on_by_ref(nodes, add_build, add_tests):
    depends_on_by_ref = {}
    for node in nodes:
        ref = _calculate_bomref(node)
        merged = depends_on_by_ref.setdefault(ref, [])
        for edge in node.edges:
            if should_add_node(edge.dst, add_build, add_tests):
                dep_ref = _calculate_bomref(edge.dst)
                if dep_ref not in merged:
                    merged.append(dep_ref)
        merged.extend(dep["bom-ref"] for dep in _annotation_deps(node)
                      if dep["bom-ref"] not in merged)
    return depends_on_by_ref
