from conan import conan_version
from conan.errors import ConanException


def cyclonedx_1_4(conanfile, name=None, add_build=False, add_tests=False, extra_info=None,
                  **kwargs):
    """
    (Experimental) Generate cyclone 1.4 SBOM with JSON format

    Creates a CycloneDX 1.4 Software Bill of Materials (SBOM) from a given dependency graph.



    Parameters:
        conanfile: The conanfile instance.
        name (str, optional): Custom name for the metadata field.
        add_build (bool, optional, default=False): Include build dependencies.
        add_tests (bool, optional, default=False): Include test dependencies.
        extra_info (dict, optional): Extra CycloneDX component fields, keyed by name, name/version, name/version@user/channel, purl or bom-ref.

    Returns:
        The generated CycloneDX 1.4 document as a string.

    Example usage:
    ```
    cyclonedx_1_4(conanfile, name="custom_name", add_build=True, add_test=True, **kwargs)
    ```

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
    embedded, embedded_deps = _embedded_components(graph, nodes,
                                                   special_id if has_special_root_node else None)

    dependencies = []
    if has_special_root_node:
        deps = {"ref": special_id,
                "dependsOn": [_calculate_bomref(d.dst) for d in graph.root.edges
                              if should_add_node(d.dst, add_build, add_tests)]
                      + embedded_deps.get(special_id, [])}
        dependencies.append(deps)
    for c in nodes:
        deps = {"ref": _calculate_bomref(c)}
        depends_on = depends_on_by_ref[deps["ref"]] + embedded_deps.get(deps["ref"], [])
        if depends_on:
            deps["dependsOn"] = depends_on
        dependencies.append(deps)

    sbom_cyclonedx_1_4 = {
        **({"components": [{
            "author": node.conanfile.author or "Unknown",
            "bom-ref": _calculate_bomref(node),
            **({"description": node.conanfile.description} if node.conanfile.description else {}),
            **({"externalReferences": [{
                "type": "website",
                "url": node.conanfile.homepage
            }]} if node.conanfile.homepage else {}),
            **({"licenses": _calculate_licenses(node.conanfile.license, node.conanfile.output)}
               if node.conanfile.license else {}),
            "name": node.name,
            "purl": f"pkg:conan/{node.name}@{node.ref.version}",
            "type": "application" if node.conanfile.package_type == "application" else "library",
            "version": str(node.ref.version),
            **_component_extra_info(extra_info, node),
        } for node in nodes] + embedded} if nodes or embedded else {}),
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
    (Experimental) Generate cyclone 1.6 SBOM with JSON format

    Creates a CycloneDX 1.6 Software Bill of Materials (SBOM) from a given dependency graph.



    Parameters:
        conanfile: The conanfile instance.
        name (str, optional): Custom name for the metadata field.
        add_build (bool, optional, default=False): Include build dependencies.
        add_tests (bool, optional, default=False): Include test dependencies.
        extra_info (dict, optional): Extra CycloneDX component fields, keyed by name, name/version, name/version@user/channel, purl or bom-ref.

    Returns:
        The generated CycloneDX 1.6 document as a string.

    Example usage:
    ```
    cyclonedx_1_6(conanfile, name="custom_name", add_build=True, add_test=True, **kwargs)
    ```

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
    embedded, embedded_deps = _embedded_components(graph, nodes,
                                                   special_id if has_special_root_node else None)

    dependencies = []
    if has_special_root_node:
        deps = {"ref": special_id,
                "dependsOn": [_calculate_bomref(d.dst)
                              for d in graph.root.edges
                              if should_add_node(d.dst, add_build, add_tests)]
                      + embedded_deps.get(special_id, [])}
        dependencies.append(deps)
    for c in nodes:
        deps = {"ref": _calculate_bomref(c)}
        depends_on = depends_on_by_ref[deps["ref"]] + embedded_deps.get(deps["ref"], [])
        if depends_on:
            deps["dependsOn"] = depends_on
        dependencies.append(deps)

    sbom_cyclonedx_1_6 = {
        **({"components": [{
            **({"authors": [{"name": node.conanfile.author}]} if node.conanfile.author else {}),
            "bom-ref": _calculate_bomref(node),
            **({"description": node.conanfile.description} if node.conanfile.description else {}),
            **({"externalReferences": [{
                "type": "website",
                "url": node.conanfile.homepage
            }]} if node.conanfile.homepage else {}),
            **({"licenses": _calculate_licenses(node.conanfile.license, node.conanfile.output)}
               if node.conanfile.license else {}),
            "name": node.name,
            "purl": f"pkg:conan/{node.name}@{node.ref.version}",
            "type": "application" if node.conanfile.package_type == "application" else "library",
            "version": str(node.ref.version),
            **_component_extra_info(extra_info, node),
        } for node in nodes] + embedded} if nodes or embedded else {}),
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


def _calculate_licenses(licenses, output):
    from conan.tools.sbom.spdx_licenses import NORMALIZED_VALID_SPDX_LICENSES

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
        output.warning(
            f"Licenses were joined as '{expression}'. "
            "The AND relationship is an assumption.", warn_tag="risk")
        return [{"expression": expression}]
    return result


def _embedded_components(graph, nodes, special_id=None):
    # Components declared in the "embedded" key of the "annotations" recipe attribute, which are
    # not Conan dependencies. Returns them, and the "dependsOn" refs of the node declaring each one.
    # If the root has no reference (conan install .), it is identified by "special_id"
    parents = [(node.conanfile, _calculate_bomref(node)) for node in nodes]
    if special_id:
        parents.append((graph.root.conanfile, special_id))
    components, edges = {}, {}
    for conanfile, parent_ref in parents:
        for entry in (conanfile.annotations or {}).get("embedded", []):
            if not isinstance(entry, dict) or not entry.get("name") or not entry.get("version"):
                raise ConanException(f"{conanfile.display_name}: 'annotations' 'embedded' must be "
                                     f"a list of dicts with 'name' and 'version', got: {entry}")
            name, version = entry["name"], str(entry["version"])
            purl = entry.get("purl", f"pkg:generic/{name}@{version}")
            component = {"bom-ref": purl, "purl": purl, "type": "library",
                         "name": name, "version": version,
                         **({"licenses": _calculate_licenses(entry["license"],
                                                             conanfile.output)}
                            if entry.get("license") else {})}
            ref = component["bom-ref"]
            components.setdefault(ref, component)
            refs = edges.setdefault(parent_ref, [])
            if ref not in refs:
                refs.append(ref)
    return list(components.values()), edges


def _match_keys(node):
    purl = f"pkg:conan/{node.name}@{node.ref.version}"
    return (node.name, f"{node.name}/{node.ref.version}", str(node.ref),
            purl, _calculate_bomref(node))


def _component_extra_info(extra_info, node):
    result = {}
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
    return depends_on_by_ref
