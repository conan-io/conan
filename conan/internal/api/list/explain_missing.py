from collections import deque

from conan.api.model import RecipeReference
from conan.internal.errors import NotFoundException
from conan.internal.graph.graph import BINARY_MISSING, BINARY_INVALID, RECIPE_CONSUMER, \
    RECIPE_VIRTUAL
from conan.internal.model.info import load_binary_info
from conan.internal.model.recipe_ref import ref_matches


class BinaryDistance:
    def __init__(self, pref, binary, expected, remote=None):
        self.remote = remote
        self.pref = pref
        self.binary_config = binary

        # Settings, special handling for os/arch
        binary_settings = binary.get("settings", {})
        expected_settings = expected.get("settings", {})

        platform = {k: v for k, v in binary_settings.items() if k in ("os", "arch")}
        expected_platform = {k: v for k, v in expected_settings.items() if k in ("os", "arch")}
        self.platform_diff = self._calculate_diff(platform, expected_platform)

        binary_settings = {k: v for k, v in binary_settings.items() if k not in ("os", "arch")}
        expected_settings = {k: v for k, v in expected_settings.items() if k not in ("os", "arch")}
        self.settings_diff = self._calculate_diff(binary_settings, expected_settings)

        self.settings_target_diff = self._calculate_diff(binary, expected, "settings_target")
        self.options_diff = self._calculate_diff(binary, expected, "options")
        self.deps_diff = self._requirement_diff(binary, expected, "requires")
        self.build_requires_diff = self._requirement_diff(binary, expected, "build_requires")
        self.python_requires_diff = self._requirement_diff(binary, expected, "python_requires")
        self.confs_diff = self._calculate_diff(binary,  expected, "conf")

    @staticmethod
    def _requirement_diff(binary_requires, expected_requires, item):
        binary_requires = binary_requires.get(item, {})
        expected_requires = expected_requires.get(item, {})
        output = {}
        binary_requires = [RecipeReference.loads(r) for r in binary_requires]
        expected_requires = [RecipeReference.loads(r) for r in expected_requires]
        binary_requires = {r.name: r for r in binary_requires}
        for r in expected_requires:
            existing = binary_requires.get(r.name)
            if not existing or r != existing:
                output.setdefault("expected", []).append(repr(r))
                output.setdefault("existing", []).append(repr(existing))
        expected_requires = {r.name: r for r in expected_requires}
        for r in binary_requires.values():
            existing = expected_requires.get(r.name)
            if not existing or r != existing:
                if repr(existing) not in output.get("expected", ()):
                    output.setdefault("expected", []).append(repr(existing))
                if repr(r) not in output.get("existing", ()):
                    output.setdefault("existing", []).append(repr(r))
        return output

    @staticmethod
    def _calculate_diff(binary_confs, expected_confs, item=None):
        if item is not None:
            binary_confs = binary_confs.get(item, {})
            expected_confs = expected_confs.get(item, {})
        output = {}
        for k, v in expected_confs.items():
            value = binary_confs.get(k)
            if value != v:
                output.setdefault("expected", []).append(f"{k}={v}")
                output.setdefault("existing", []).append(f"{k}={value}")
        for k, v in binary_confs.items():
            value = expected_confs.get(k)
            if value != v:
                if f"{k}={value}" not in output.get("expected", ()):
                    output.setdefault("expected", []).append(f"{k}={value}")
                if f"{k}={v}" not in output.get("existing", ()):
                    output.setdefault("existing", []).append(f"{k}={v}")
        return output

    def __lt__(self, other):
        return self.distance < other.distance

    def explanation(self):
        if self.platform_diff:
            return "This binary belongs to another OS or Architecture, highly incompatible."
        if self.settings_diff:
            return "This binary was built with different settings."
        if self.settings_target_diff:
            return "This binary was built with different settings_target."
        if self.options_diff:
            return "This binary was built with the same settings, but different options"
        if self.deps_diff:
            return "This binary has same settings and options, but different dependencies"
        if self.build_requires_diff:
            return "This binary has same settings, options and dependencies, but different build_requires"
        if self.python_requires_diff:
            return "This binary has same settings, options and dependencies, but different python_requires"
        if self.confs_diff:
            return "This binary has same settings, options and dependencies, but different confs"
        return "This binary is an exact match for the defined inputs"

    @property
    def distance(self):
        return (len(self.platform_diff.get("expected", [])),
                len(self.settings_diff.get("expected", [])),
                len(self.settings_target_diff.get("expected", [])),
                len(self.options_diff.get("expected", [])),
                len(self.deps_diff.get("expected", [])),
                len(self.build_requires_diff.get("expected", [])),
                len(self.python_requires_diff.get("expected", [])),
                len(self.confs_diff.get("expected", [])))

    def serialize(self):
        return {"platform": self.platform_diff,
                "settings": self.settings_diff,
                "settings_target": self.settings_target_diff,
                "options": self.options_diff,
                "dependencies": self.deps_diff,
                "build_requires": self.build_requires_diff,
                "python_requires": self.python_requires_diff,
                "confs": self.confs_diff,
                "explanation": self.explanation()}


_MAX_CLOSEST = 10
_LOCAL_CACHE = "Local Cache"


def _parse_requirement(text):
    """ split a conaninfo requirement line, like 'liba/1.Y.Z' or 'liba/1.0#rrev:package_id' """
    package_id = recipe_revision = None
    if ":" in text:
        text, package_id = text.split(":", 1)
    if "#" in text:
        text, recipe_revision = text.split("#", 1)
    return RecipeReference.loads(text), recipe_revision, package_id


def _as_list(value):
    if not value:
        return []
    return list(value)


class MissingBinariesExplainer:
    """ Analyzes the missing (and invalid) binaries of a dependency graph, comparing them with
    the closest existing binaries in the cache and remotes. When the difference is in the
    dependencies, it follows them upstream, so the root causes can be reported, like a new
    version resolved by a version range, a changed option of a transitive dependency, etc.
    """
    def __init__(self, deps_graph, configurations, remotes):
        self._graph = deps_graph
        self._configurations = configurations
        self._remotes = remotes or []
        self._ids = {n: str(i) for i, n in enumerate(deps_graph.nodes)}
        self._candidates_cache = {}
        self._remote_errors = {}
        self._entries = {}
        self._parents = self._compute_parents()
        self._overrides = None

    def explain(self, missing=None):
        targets = []
        for node in self._graph.nodes:
            if node.recipe in (RECIPE_CONSUMER, RECIPE_VIRTUAL) or node.ref is None:
                continue
            if node.binary in (BINARY_MISSING, BINARY_INVALID):
                targets.append(node)
            elif missing and ref_matches(node.ref, missing, is_consumer=None):
                targets.append(node)
        for node in targets:
            self._explain_node(node, role="requested" if node.binary not in
                               (BINARY_MISSING, BINARY_INVALID) else None)

        return {"missing": [self._ids[n] for n in targets],
                "nodes": self._entries,
                "root_causes": self._root_causes(),
                "remote_errors": self._remote_errors}

    def _name(self, node):
        if node.ref is not None:
            return node.ref.repr_notime()
        return "conanfile" if node.path else "cli"

    def _compute_parents(self):
        root = self._graph.root
        parents = {root: None}
        opened = deque([root])
        while opened:
            node = opened.popleft()
            for edge in node.edges:
                if edge.dst not in parents:
                    parents[edge.dst] = node
                    opened.append(edge.dst)
        return parents

    def _path(self, node):
        path = []
        while node is not None:
            path.append({"id": self._ids[node], "ref": self._name(node)})
            node = self._parents.get(node)
        return list(reversed(path))

    def _candidates(self, ref):
        key = ref.repr_notime()
        result = self._candidates_cache.get(key)
        if result is not None:
            return result
        result = []
        try:
            result.extend((pref, data, None) for pref, data in self._configurations(ref).items())
        except NotFoundException:
            pass
        for remote in self._remotes:
            try:
                configurations = self._configurations(ref, remote=remote)
            except NotFoundException:
                continue
            except Exception as e:
                self._remote_errors[remote.name] = str(e)
                continue
            result.extend((pref, data, remote) for pref, data in configurations.items())
        self._candidates_cache[key] = result
        return result

    def _explain_node(self, node, role=None, previous_package_id=None):
        node_id = self._ids[node]
        entry = self._entries.get(node_id)
        if entry is not None:
            return entry
        if role is None:
            roles = {BINARY_MISSING: "missing", BINARY_INVALID: "invalid"}
            role = roles.get(node.binary, "changed")
        expected = load_binary_info(node.conanfile.info.dumps())
        entry = {"ref": node.ref.repr_notime(),
                 "package_id": node.package_id,
                 "context": node.context,
                 "binary": node.binary,
                 "role": role,
                 "path": self._path(node),
                 "required_by": [{"id": self._ids[e.src], "ref": self._name(e.src)}
                                 for e in node.dependants],
                 "info": expected,
                 "closest_binaries": [],
                 "causes": []}
        self._entries[node_id] = entry

        if node.binary == BINARY_INVALID:
            reason = node.conanfile.info.invalid
            entry["causes"].append({"type": "invalid",
                                    "message": f"The configuration of {node.ref} is invalid: "
                                               f"{reason}"})
            return entry

        candidates = [BinaryDistance(pref, data, expected, remote)
                      for pref, data, remote in self._candidates(node.ref)]
        if previous_package_id is not None:
            entry["previous_package_id"] = previous_package_id
            candidates = [c for c in candidates if c.pref.package_id == previous_package_id]
            if not candidates:
                entry["causes"].append(
                    {"type": "unknown",
                     "message": f"The package_id of {node.ref} changed from "
                                f"{previous_package_id} to {node.package_id}, but the previous "
                                "binary could not be found in the cache or the remotes to "
                                "compare them"})
                return entry
        elif not candidates:
            remotes = ", ".join(r.name for r in self._remotes) or "no remotes"
            entry["causes"].append(
                {"type": "no_binaries",
                 "message": f"There are no binaries at all for {node.ref.repr_notime()} in the "
                            f"cache or the remotes ({remotes}). The recipe revision is new or "
                            "was never built"})
            return entry

        candidates.sort()
        best_distance = candidates[0].distance
        closest = {}
        total = 0
        for candidate in candidates:
            if candidate.distance != best_distance:
                break
            remote = candidate.remote.name if candidate.remote else _LOCAL_CACHE
            pkg_id = candidate.pref.package_id
            existing = closest.get(pkg_id)
            if existing is not None:
                existing["remotes"].append(remote)
                continue
            total += 1
            if len(closest) < _MAX_CLOSEST:
                closest[pkg_id] = {"package_id": pkg_id,
                                   "remotes": [remote],
                                   "info": candidate.binary_config,
                                   "diff": candidate.serialize()}
        entry["closest_binaries"] = list(closest.values())
        entry["closest_binaries_total"] = total
        entry["causes"] = self._causes(node, candidates[0], expected)
        if not entry["causes"]:
            entry["exact_match"] = True
        return entry

    def _causes(self, node, best, expected):
        causes = []
        ref = node.ref
        diff = best.serialize()
        messages = {"platform": f"Binaries of {ref} exist only for a different os/arch",
                    "settings": f"Binaries of {ref} were built with different settings",
                    "settings_target": f"Binaries of {ref} were built with different "
                                       "settings_target",
                    "options": f"Binaries of {ref} were built with different options",
                    "confs": f"Binaries of {ref} were built with different confs that "
                             "affect the package_id",
                    "python_requires": f"Binaries of {ref} were built with different "
                                       "python_requires"}
        for kind, msg in messages.items():
            kind_diff = diff.get(kind)
            if kind_diff:
                expected_values = kind_diff.get("expected", [])
                existing_values = kind_diff.get("existing", [])
                causes.append({"type": kind,
                               "expected": expected_values,
                               "existing": existing_values,
                               "message": f"{msg}: expected {', '.join(expected_values)}, "
                                          f"existing {', '.join(existing_values)}"})
        for section in ("requires", "build_requires"):
            causes.extend(self._dependency_causes(node, section, expected, best.binary_config))
        return causes

    def _dependency_causes(self, node, section, expected_info, binary_info):
        build = section == "build_requires"
        expected = {}
        for item in _as_list(expected_info.get(section)):
            parsed = _parse_requirement(item)
            expected[parsed[0].name] = (item, ) + parsed
        existing = {}
        for item in _as_list(binary_info.get(section)):
            parsed = _parse_requirement(item)
            existing[parsed[0].name] = (item, ) + parsed
        deps = {}
        for transitive in node.transitive_deps.values():
            dep = transitive.node
            if dep is not None and dep.ref is not None and transitive.require.build == build:
                deps.setdefault(dep.ref.name, dep)

        causes = []
        names = list(expected) + [n for n in existing if n not in expected]
        for name in names:
            exp = expected.get(name)
            ext = existing.get(name)
            if exp and ext and exp[0] == ext[0]:
                continue
            dep = deps.get(name)
            dep_ref = dep.ref.repr_notime() if dep is not None else name
            cause = {"type": "build_requires" if build else "dependency",
                     "dependency": dep_ref,
                     "expected": exp[0] if exp else None,
                     "existing": ext[0] if ext else None}
            if ext is None:
                change = "added"
                msg = f"{node.ref} now depends on {dep_ref}, but its existing binaries " \
                      "were built without it"
            elif exp is None:
                change = "removed"
                msg = f"{node.ref} does not depend anymore on {name}, but its existing " \
                      f"binaries were built with {ext[0]}"
            else:
                _, exp_ref, exp_rrev, exp_pkg_id = exp
                _, ext_ref, ext_rrev, ext_pkg_id = ext
                if exp_ref != ext_ref:
                    change = "version"
                    msg = f"The existing binaries of {node.ref} were built with {ext_ref}, " \
                          f"but the graph now resolves {exp_ref}"
                elif exp_rrev != ext_rrev:
                    change = "recipe_revision"
                    msg = f"The existing binaries of {node.ref} were built with a different " \
                          f"recipe revision of {name} ({ext_rrev}), the graph now resolves " \
                          f"{exp_rrev}"
                elif exp_pkg_id != ext_pkg_id:
                    change = "package_id"
                    msg = f"The existing binaries of {node.ref} were built with a different " \
                          f"binary of {name} (package_id {ext_pkg_id}), the graph now needs " \
                          f"package_id {exp_pkg_id}"
                else:
                    change = "other"
                    msg = f"The existing binaries of {node.ref} were built with {ext[0]}, " \
                          f"the graph now needs {exp[0]}"
            cause["change"] = change
            cause["message"] = msg
            if dep is not None:
                dep_id = self._ids[dep]
                cause["dependency_id"] = dep_id
                cause["dependency_binary"] = dep.binary
                if dep.binary in (BINARY_MISSING, BINARY_INVALID):
                    self._explain_node(dep)
                    cause["upstream"] = dep_id
                elif change == "package_id":
                    self._explain_node(dep, previous_package_id=ext[3])
                    cause["upstream"] = dep_id
                if change == "package_id" and "upstream" in cause:
                    cause["propagated"] = True
                if change in ("version", "recipe_revision", "added"):
                    cause["resolution"] = self._resolution(dep)
            causes.append(cause)
        return causes

    def _resolution(self, dep):
        result = {"required_by": []}
        for edge in dep.dependants:
            require = edge.require
            requirement = require.serialize()["require"]
            item = {"id": self._ids[edge.src],
                    "ref": self._name(edge.src),
                    "requirement": requirement,
                    "resolved": str(require.ref)}
            if "[" in requirement:
                item["version_range"] = True
            if require.overriden_ref is not None:
                item["overridden_from"] = require.overriden_ref.repr_notime()
            if require.force:
                item["force"] = True
            result["required_by"].append(item)
        if self._overrides is None:
            self._overrides = self._graph.overrides()
        overrides = {k.repr_notime(): sorted(v.repr_notime() for v in values if v is not None)
                     for k, values in self._overrides.items() if k.name == dep.ref.name}
        if overrides:
            result["overrides"] = overrides
        return result

    def _root_causes(self):
        upstream = {}
        for node_id, entry in self._entries.items():
            upstream[node_id] = [c["upstream"] for c in entry["causes"] if c.get("propagated")]

        def reaches(node_id, targets):
            opened = [node_id]
            visited = set()
            while opened:
                current = opened.pop()
                if current in targets:
                    return True
                if current in visited:
                    continue
                visited.add(current)
                opened.extend(upstream.get(current, []))
            return False

        groups = {}
        for node_id, entry in self._entries.items():
            for index, cause in enumerate(entry["causes"]):
                if cause.get("propagated"):
                    continue
                change = cause.get("change")
                if change in ("version", "recipe_revision") and "dependency_id" in cause:
                    key = (cause["dependency_id"], change)
                    origin, origin_ref = cause["dependency_id"], cause["dependency"]
                else:
                    key = (node_id, index)
                    origin, origin_ref = node_id, entry["ref"]
                group = groups.get(key)
                if group is None:
                    group = groups[key] = {"origin": origin,
                                           "ref": origin_ref,
                                           "type": cause["type"]}
                    if change:
                        group["change"] = change
                    group["found_in"] = []
                group["found_in"].append({"id": node_id, "ref": entry["ref"], "cause": index})

        result = []
        for group in groups.values():
            found_in = set(f["id"] for f in group["found_in"])
            group["affects"] = [i for i, e in self._entries.items()
                                if e["role"] in ("missing", "invalid") and reaches(i, found_in)]
            causes = [self._entries[f["id"]]["causes"][f["cause"]] for f in group["found_in"]]
            group["message"] = self._root_message(group, causes)
            group["hints"] = self._hints(group, causes)
            result.append(group)
        result.sort(key=lambda g: -len(g["affects"]))
        for index, group in enumerate(result):
            for affected in group["affects"]:
                self._entries[affected].setdefault("root_causes", []).append(index)
        return result

    def _root_message(self, group, causes):
        if len(causes) == 1:
            return causes[0]["message"]
        dep = group["ref"].split("#")[0]
        consumers = ", ".join(f["ref"].split("#")[0] for f in group["found_in"])
        if group.get("change") == "version":
            existing = sorted(set(str(_parse_requirement(c["existing"])[0]) for c in causes))
            return f"{dep} is now resolved in the graph, but the existing binaries of " \
                   f"{consumers} were built with {', '.join(existing)}"
        return f"The recipe revision of {dep} changed, and the existing binaries of " \
               f"{consumers} were built with a different one"

    def _hints(self, group, causes):
        affected = [self._entries[i]["ref"].split("#")[0] for i in group["affects"]
                    if self._entries[i]["role"] == "missing"]
        hints = []
        kind = group["type"]
        change = group.get("change")
        if kind == "invalid":
            hints.append("This configuration is not supported by the recipe (its validate() "
                         "method raised), change the profile or options so it becomes valid")
        elif kind in ("settings", "platform", "settings_target"):
            hints.append("Check the profile settings, they don't match the ones used to build "
                         "the existing binaries")
        elif kind == "options":
            hints.append("Check the options defined in the profile, the command line, or in "
                         "the consumers recipes (default_options, configure()), they don't match "
                         "the ones used to build the existing binaries")
        elif kind == "confs":
            hints.append("Check the confs in the profile or global.conf that affect the "
                         "package_id (tools.info.package_id:confs)")
        elif kind == "python_requires":
            hints.append("The python_requires resolved now differ from the ones used to build "
                         "the existing binaries")
        elif change == "version":
            ranges = {}
            for cause in causes:
                for r in cause.get("resolution", {}).get("required_by", []):
                    if r.get("version_range"):
                        consumers = ranges.setdefault((r["requirement"], r["resolved"]), [])
                        consumer = r["ref"].split("#")[0]
                        if consumer not in consumers:
                            consumers.append(consumer)
            for (requirement, resolved), consumers in ranges.items():
                hints.append(f"The version range '{requirement}' required by "
                             f"{', '.join(consumers)} resolved to {resolved}. To keep using "
                             "the existing binaries, pin the previous version with a lockfile "
                             "or narrow the range")
            if not ranges:
                hints.append(f"Check why the version of {group['ref'].split('#')[0]} changed "
                             "(requirements, overrides, lockfile)")
        elif change == "recipe_revision":
            hints.append(f"The recipe of {group['ref'].split('#')[0]} changed (new revision). "
                         "To keep using the existing binaries, lock the previous recipe "
                         "revision with a lockfile")
        elif change in ("added", "removed"):
            hints.append(f"The dependencies of {group['ref'].split('#')[0]} changed, so its "
                         "binaries must be rebuilt")
        if affected:
            build_args = " ".join(f"--build=missing:{r}" for r in affected)
            hints.append(f"Build the affected binaries from source: {build_args}")
        return hints
