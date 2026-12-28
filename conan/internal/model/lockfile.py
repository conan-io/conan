import fnmatch
import json
import os

from conan.api.output import ConanOutput
from conan.internal.graph.graph import RECIPE_VIRTUAL, RECIPE_CONSUMER, CONTEXT_BUILD, Overrides
from conan.errors import ConanException
from conan.api.model import RecipeReference
from conan.internal.model.version_range import VersionRange
from conan.internal.util.files import load, save

LOCKFILE = "conan.lock"
LOCKFILE_VERSION = "0.5"


class _LockRequires:
    """
    This is an ordered set of locked references.
    It is implemented this way to allow adding package_id:prev information later,
    otherwise it could be a bare list
    """
    def __init__(self):
        self._requires = {}  # {require: package_ids}

    def __eq__(self, other):
        return self._requires == other._requires

    def refs(self):
        return self._requires.keys()

    def get(self, item):
        return self._requires.get(item)

    def serialize(self):
        result = []
        for k, v in self._requires.items():
            if v is None:
                result.append(repr(k))
            else:
                result.append((repr(k), v))
        return result

    @staticmethod
    def deserialize(data):
        result = _LockRequires()
        for d in data:
            if isinstance(d, str):
                result._requires[RecipeReference.loads(d)] = None
            else:
                result._requires[RecipeReference.loads(d[0])] = d[1]
        return result

    def add(self, ref, package_ids=None):
        if ref.revision is not None:
            old_package_ids = self._requires.pop(ref, None)  # Get existing one
            if old_package_ids is not None:
                if package_ids is not None:
                    assert isinstance(old_package_ids, dict)
                    old_package_ids.update(package_ids)
                package_ids = old_package_ids
            self._requires[ref] = package_ids
        else:  # Manual addition of something without revision
            existing = {r: r for r in self._requires}.get(ref)
            if existing and existing.revision is not None:
                raise ConanException(f"Cannot add {ref} to lockfile, already exists")
            self._requires[ref] = package_ids

    def remove(self, pattern):
        ref = RecipeReference.loads(pattern)
        version = str(ref.version)
        remove = []
        if version.startswith("[") and version.endswith("]"):
            version_range = VersionRange(version[1:-1])
            for k, v in self._requires.items():
                if fnmatch.fnmatch(k.name, ref.name) and version_range.contains(k.version, None):
                    new_pattern = f"{k.name}/*@{ref.user or ''}"
                    new_pattern += f"/{ref.channel}" if ref.channel else ""
                    if k.matches(new_pattern, False):
                        remove.append(k)
        else:
            remove = [k for k in self._requires if k.matches(pattern, False)]
        self._requires = {k: v for k, v in self._requires.items() if k not in remove}
        return remove

    def update(self, refs, name):
        if not refs:
            return
        for r in refs:
            r = RecipeReference.loads(r)
            new_reqs = {}
            for k, v in self._requires.items():
                if r.name == k.name:
                    ConanOutput().info(f"Replacing {name}: {k.repr_notime()} -> {repr(r)}")
                else:
                    new_reqs[k] = v
            self._requires = new_reqs
            self._requires[r] = None  # No package-id at the moment
        self.sort()

    def sort(self):
        self._requires = dict(reversed(sorted(self._requires.items())))

    def merge(self, other):
        """
        If the same reference is defined with and without revision, the one with revision is
        more specific and prevails, independently of the order of the merged lockfiles.
        Different revisions of the same reference are kept, they are not the same entry

        :type other: _LockRequires
        """
        for k, v in other._requires.items():
            if k in self._requires:
                package_ids = self._requires[k]
                if package_ids is not None:  # add the new package ids to the existing ones
                    package_ids.update(v or {})
                    v = package_ids
                if k.revision is not None:  # the stored key might not have revision, replace it
                    del self._requires[k]
            self._requires[k] = v
        self.sort()


class Lockfile:

    def __init__(self, deps_graph=None, lock_packages=False):
        self._requires = _LockRequires()
        self._python_requires = _LockRequires()
        self._build_requires = _LockRequires()
        self._conf_requires = _LockRequires()
        self._overrides = Overrides()
        self.partial = False
        self.path = None

        if deps_graph is None:
            return

        self.update_lock(deps_graph, lock_packages)

    def __eq__(self, other):
        # The timestamps of the references don't affect their equality
        return (self._requires, self._build_requires, self._python_requires, self._conf_requires,
                self._overrides) == (other._requires, other._build_requires,
                                     other._python_requires, other._conf_requires,
                                     other._overrides)

    def update_lock(self, deps_graph, lock_packages=False, lock_overrides=True):
        for graph_node in deps_graph.nodes:
            try:
                for r in graph_node.conanfile.python_requires.all_refs():
                    self._python_requires.add(r)
            except AttributeError:
                pass
            if graph_node.recipe in (RECIPE_VIRTUAL, RECIPE_CONSUMER) or graph_node.ref is None:
                continue
            assert graph_node.conanfile is not None

            pids = {graph_node.package_id: graph_node.prev} if lock_packages else None
            if graph_node.context == CONTEXT_BUILD:
                self._build_requires.add(graph_node.ref, pids)
            else:
                self._requires.add(graph_node.ref, pids)

        if lock_overrides:
            self._overrides.update(deps_graph.overrides())

        self._requires.sort()
        self._build_requires.sort()
        self._python_requires.sort()
        self._conf_requires.sort()

    @staticmethod
    def load(path):
        if not path or not os.path.isfile(path):
            raise ConanException("Missing lockfile in: %s" % path)
        content = load(path)
        try:
            lockfile = Lockfile.loads(content)
        except Exception as e:
            raise ConanException("Error parsing lockfile '{}': {}".format(path, e))
        lockfile.path = path
        return lockfile

    @staticmethod
    def loads(content):
        return Lockfile.deserialize(json.loads(content))

    def dumps(self):
        return json.dumps(self.serialize(), indent=4)

    def save(self, path):
        save(path, self.dumps() + "\n")

    def merge(self, other):
        """
        :type other: Lockfile
        """
        self._requires.merge(other._requires)
        self._build_requires.merge(other._build_requires)
        self._python_requires.merge(other._python_requires)
        self._conf_requires.merge(other._conf_requires)
        self._overrides.update(other._overrides)

    def add(self, requires=None, build_requires=None, python_requires=None, config_requires=None):
        """ adding new things manually will trigger the sort() of the locked list, so lockfiles
        alwasys keep the ordered lists. This means that for some especial edge cases it might
        be necessary to allow removing from a lockfile, for example to test an older version
        than the one locked (in general adding works better for moving forward to newer versions)
        """
        if requires:
            for r in requires:
                self._requires.add(r)
            self._requires.sort()
        if build_requires:
            for r in build_requires:
                self._build_requires.add(r)
            self._build_requires.sort()
        if python_requires:
            for r in python_requires:
                self._python_requires.add(r)
            self._python_requires.sort()
        if config_requires:
            for r in config_requires:
                self._conf_requires.add(r)
            self._conf_requires.sort()

    def remove(self, requires=None, build_requires=None, python_requires=None, config_requires=None):
        def _remove(reqs, self_reqs, name):
            if reqs:
                removed = []
                for r in reqs:
                    removed.extend(self_reqs.remove(r))
                for d in removed:
                    ConanOutput().info(f"Removed locked {name}: {d.repr_notime()}")

        _remove(requires, self._requires, "require")
        _remove(build_requires, self._build_requires, "build_require")
        _remove(python_requires, self._python_requires, "python_require")
        _remove(config_requires, self._conf_requires, "config_requires")

    def update(self, requires=None, build_requires=None, python_requires=None, config_requires=None):
        self._requires.update(requires, "require")
        self._build_requires.update(build_requires, "build_requires")
        self._python_requires.update(python_requires, "python_requires")
        self._conf_requires.update(config_requires, "config_requires")

    @staticmethod
    def deserialize(data):
        """ constructs a Lockfile from a json like dict
        """
        graph_lock = Lockfile()
        version = data.get("version")
        if version and version != LOCKFILE_VERSION:
            raise ConanException("This lockfile was created with an incompatible "
                                 "version. Please regenerate the lockfile")
        if "requires" in data:
            graph_lock._requires = _LockRequires.deserialize(data["requires"])
        if "build_requires" in data:
            graph_lock._build_requires = _LockRequires.deserialize(data["build_requires"])
        if "python_requires" in data:
            graph_lock._python_requires = _LockRequires.deserialize(data["python_requires"])
        if "overrides" in data:
            graph_lock._overrides = Overrides.deserialize(data["overrides"])
        if "config_requires" in data:
            graph_lock._conf_requires = _LockRequires.deserialize(data["config_requires"])
        return graph_lock

    def serialize(self):
        """ returns the object serialized as a dict of plain python types
        that can be converted to json
        """
        result = {"version": LOCKFILE_VERSION}
        if self._requires:
            result["requires"] = self._requires.serialize()
        if self._build_requires:
            result["build_requires"] = self._build_requires.serialize()
        if self._python_requires:
            result["python_requires"] = self._python_requires.serialize()
        if self._overrides:
            result["overrides"] = self._overrides.serialize()
        if self._conf_requires:
            result["config_requires"] = self._conf_requires.serialize()
        return result

    def resolve_locked(self, node, require, resolve_prereleases):
        if require.build or node.context == CONTEXT_BUILD:
            locked_refs = self._build_requires.refs()
            kind = "build_requires"
        elif node.is_conf:
            locked_refs = self._conf_requires.refs()
            kind = "config_requires"
        else:
            locked_refs = self._requires.refs()
            kind = "requires"
        try:
            self._resolve(require, locked_refs, resolve_prereleases, kind)
        except ConanException:
            overrides = self._overrides.get(require.ref)
            if overrides is not None and len(overrides) > 1:
                msg = f"Override defined for {require.ref}, but multiple possible overrides" \
                      f" {overrides}. You might need to apply the 'conan graph build-order'" \
                      f" overrides for correctly building this package with this lockfile"
                ConanOutput().error(msg, error_type="exception")
            raise

    def resolve_overrides(self, require, context):
        """ The lockfile contains the overrides to be able to inject them when the lockfile is
        applied to upstream dependencies, that have the overrides downstream
        """
        if not self._overrides:
            return

        overriden = self._overrides.get(require.ref)
        if overriden and len(overriden) == 1:
            override_ref = next(iter(overriden))
            locked_refs = self._build_requires.refs() if context == "build" else self._requires.refs()
            if override_ref not in locked_refs:
                return  # The override came from the other context
            require.overriden_ref = require.overriden_ref or require.ref.copy()
            require.override_ref = override_ref
            require.ref = override_ref

    def resolve_prev(self, node):
        if node.context == CONTEXT_BUILD:
            prevs = self._build_requires.get(node.ref)
        else:
            prevs = self._requires.get(node.ref)
        if prevs:
            return prevs.get(node.package_id)

    def check_config_requires(self, installed_refs):
        # Validates that the given installed configuration packages satisfy the current lockfile
        # For that to happen, the installed conf packages must match the lockfile ones
        # Lockfile ones can be partial, like not containing recipe-revision
        # And also all 'config_requires' in the lockfile must have a configuration package for them
        # In case of a lockfile containing several constraints, one per package name must exist
        lockfile_refs = set(self._conf_requires.refs())
        if not lockfile_refs:
            return  # If lockfile is not locking config_requires, do nothing, would break

        # Group by package name. Several constraints per name are allowed, but one installed
        # package per name is enough, and the hint shows the first locked reference.
        lockfile_refs_by_name = {}
        for r in self._conf_requires.refs():
            lockfile_refs_by_name.setdefault(r.name, []).append(r)

        def install_hint(refs):
            if not refs:
                return ""
            hints = "\n".join(f"  conan config install-pkg {r.repr_notime()}" for r in refs)
            return ("\n\nIf the configuration packages are listed in a conanconfig.yml file, "
                    "install them all at once:\n"
                    "  conan config install-pkg <path to conanconfig.yml>\n"
                    "\nOtherwise, install the packages from the lockfile one by one:\n"
                    f"{hints}")

        # Existing installed config packages must exist in the lockfile
        not_locked = [r for r in installed_refs if r not in lockfile_refs]
        if not_locked:
            # Lockfile entries of the same package names that are not installed yet
            to_install = []
            for name in dict.fromkeys(r.name for r in not_locked):
                for ref in lockfile_refs_by_name.get(name, []):
                    if ref not in installed_refs and ref not in to_install:
                        to_install.append(ref)
            raise ConanException(f"Installed config packages {not_locked} not in the lockfile"
                                 f"{install_hint(to_install)}")

        # Config-requires in the lockfile must be installed, at least 1 per package name
        not_installed = []
        for refs in lockfile_refs_by_name.values():
            if not any(r in installed_refs for r in refs):
                not_installed.extend(refs)
        if not_installed:
            not_installed_str = ", ".join(r.repr_notime() for r in not_installed)
            raise ConanException("There are config packages in lockfile "
                                 f"'config_requires' not installed: [{not_installed_str}]"
                                 f"{install_hint(not_installed)}")

    def _resolve(self, require, locked_refs, resolve_prereleases, kind):
        version_range = require.version_range
        ref = require.ref
        matches = [r for r in locked_refs if r.name == ref.name and r.user == ref.user and
                   r.channel == ref.channel]
        if version_range:
            for m in matches:
                if version_range.contains(m.version, resolve_prereleases):
                    require.ref = m
                    break
            else:
                if not self.partial:
                    raise self._not_locked(ref, kind)
        else:
            ref = require.ref
            if ref.revision is None:
                for m in matches:
                    if m.version == ref.version:
                        require.ref = m
                        break
                else:
                    if not self.partial:
                        raise self._not_locked(ref, kind)
            else:
                if ref not in matches and not self.partial:
                    raise self._not_locked(repr(ref), kind)

    def _not_locked(self, ref, kind):
        msg = f"Requirement '{ref}' not in lockfile '{kind}'"
        if self.path:
            msg += ("\nTo add it and keep the other locked versions, pass --lockfile-partial "
                    f"--lockfile-out=\"{self.path}\" to a command that updates lockfiles, such as "
                    "'conan install' or 'conan lock create'.")
        return ConanException(msg)

    def resolve_locked_pyrequires(self, require, resolve_prereleases=None):
        locked_refs = self._python_requires.refs()  # CHANGE
        self._resolve(require, locked_refs, resolve_prereleases, "python_requires")
