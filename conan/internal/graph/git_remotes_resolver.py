import hashlib
import os
import re
import subprocess

from conan.api.output import ConanOutput
from conan.errors import ConanException
from conan.internal.api.export import cmd_export
from conan.internal.graph.proxy import should_update_reference
from conan.internal.util.files import remove_if_dirty, rmdir, set_dirty_context_manager


class GitRemotesResolver:

    def __init__(self, cache):
        self._cache = cache
        self._clones_base = cache.git_clones_folder

    @staticmethod
    def _get_url(repo):
        # Maybe we need to extend this to gitlab too, we could check a "gl:org/repo" format
        return f"https://github.com/{repo}.git"

    @staticmethod
    def _validate_git_ref(ref, git_ref):
        """A git ref must be a single branch/tag/commit name, as accepted by
        'git check-ref-format'. Notably it cannot start with '-' (it would be parsed by
        'git checkout' as an option, e.g. '--detach') nor contain whitespace."""
        # Characters/sequences git forbids in ref names (see git-check-ref-format)
        invalid = (git_ref.startswith("-") or git_ref.startswith("/") or git_ref.endswith("/")
                   or git_ref.endswith(".") or git_ref.endswith(".lock")
                   or ".." in git_ref or "@{" in git_ref or "//" in git_ref
                   or git_ref == "@"
                   or any(c in git_ref for c in " ~^:?*[\\\x7f")
                   or any(ord(c) < 32 for c in git_ref))
        if invalid:
            raise ConanException(f"Requirement '{ref}': invalid git ref '{git_ref}'. It must be "
                                 "a single valid branch, tag or commit name: no spaces, "
                                 "cannot start with '-', and cannot contain any of "
                                 "'~ ^ : ? * [ \\' or '..'")

    def prefetch(self, node, require, update, loader, editable_packages, lockfile=None):
        """If the requirement declares a git= source, clone and export it into the local
        cache before range resolution and proxy lookup run. Mirrors the
        _resolve_replace_requires pattern — invoked early in _initialize_requires so the
        rest of graph resolution is transparent (proxy just finds the recipe in cache).

        Semantics:
          - The recipe revision IS the git commit SHA (revision_mode='scm' is forced
            during export). A lockfile captured today pins the exact commit, so a
            later reinstall from that lockfile can reproduce the build even if a
            branch tip has moved in the meantime.
          - Version ranges are allowed. The clone runs first, the recipe declares its
            own version, and the resolver validates that the declared version is
            within the require's range.
        """
        ref = require.ref
        # replace_requires ran: _resolve_replace_requires copies the original ref into
        # _required_ref BEFORE mutating ref. If (name, version, user, channel) changed,
        # the require was RENAMED and git= (which hardcodes a specific package identity)
        # cannot follow — replace_requires wins. If only the revision was added, the
        # replacement is compatible with git= and its revision drives the checkout.
        output = ConanOutput(scope=str(node))
        orig_ref = require._required_ref  # noqa
        if orig_ref is not ref:
            if (ref.name != orig_ref.name or ref.version != orig_ref.version
                    or ref.user != orig_ref.user or ref.channel != orig_ref.channel):
                output.warning(f"Ignoring git={require.git}: 'replace_requires' "
                               f"renamed the require ({orig_ref} → {ref}) and took precedence "
                               f"over the git= source.")
                return
            # Otherwise: replacement only added a revision — fall through, and the
            # revision-driven checkout logic below will pick it up.

        # Editable takes precedence over git=: a local editable is a stronger
        # override than a hardcoded remote source.
        if editable_packages is not None and editable_packages.get(ref) is not None:
            output.info(f"Ignoring git={require.git}: package is in editable mode.")
            return

        git = require.git  # raw string: "org/repo" or "org/repo@ref"
        # split on the FIRST '@' — org/repo cannot contain '@' (GitHub disallows it),
        # so anything after is the ref, even if the ref itself contains '@'
        idx = git.split("@", 1)
        if len(idx) == 2 and not idx[1]:
            raise ConanException(f"Requirement '{ref}': git={git} has a trailing '@' with no ref. "
                                 "Drop the '@' or specify a branch/tag/commit.")
        repo, git_ref = idx if len(idx) == 2 else (idx[0], None)

        # Reconcile the two ways to pin a commit: an explicit recipe revision on the
        # require ('pkg/version#<sha>') vs a ref in git= ('org/repo@<sha>'). Under
        # revision_mode='scm' the recipe revision IS the git commit.
        #
        # Rule: only the RECIPE-authored combination (both #revision and @ref written
        # by the recipe author) is a contradiction. If the revision was added from
        # outside the recipe (replace_requires, later lockfile peek), it wins over
        # git=@ref silently — those are explicit out-of-recipe overrides and Conan
        # cannot tell from ref shape whether @ref is mutable, so it just trusts them.
        # _required_ref carries the pre-replace state; if it has a revision, the
        # recipe itself declared one.
        if orig_ref.revision and git_ref:
            raise ConanException(f"Requirement '{ref}' pins a revision and git={git} also pins "
                                 "a ref — use only one")
        if ref.revision:
            git_ref = ref.revision  # recipe-authored (git_ref is None here) or override

        # Lockfile-driven checkout: if a matching entry is locked with a revision
        # (git commit SHA under our revision_mode='scm' contract), use it as the
        # checkout target so reinstalls reproduce the exact commit even if the
        # branch has moved upstream. Peek only — do NOT let resolve_locked mutate
        # require.ref to share identity with the lockfile's internal ref (that
        # would cause our later revision assignment to poison the lockfile).
        if lockfile is not None:
            saved_ref = require.ref
            try:
                lockfile.resolve_locked(node, require, resolve_prereleases=None)
                locked_rev = require.ref.revision
            except ConanException:
                locked_rev = None
            finally:
                require.ref = saved_ref
            if locked_rev:
                git_ref = locked_rev

        if git_ref:
            self._validate_git_ref(ref, git_ref)

        url = self._get_url(repo)
        force_clone = should_update_reference(ref, update)
        version_range = require.version_range

        output = ConanOutput(scope=str(ref))
        if force_clone:
            output.info(f"Updating from git remote '{url}'...")
        elif not version_range:
            # Cache-first shortcut only makes sense for a fully-resolved ref.
            # With a range, we need to re-resolve which concrete version applies.
            try:
                if ref.revision:
                    # Specific revision pinned (recipe / replace_requires / lockfile) —
                    # only accept an exact match in the cache
                    _ = self._cache.recipe_layout(ref)
                else:
                    layout = self._cache.recipe_layout_latest(ref)
                    require.ref.revision = layout.reference.revision
                output.info(f"Found in cache (configured via git remote '{url}')")
                return
            except ConanException:
                pass  # Not in cache — proceed with clone+export
            output.info(f"Not found in local cache, resolving from git remote '{url}'")

        if git_ref:
            output.info(f"  git ref: {git_ref}")

        # With a version range, let the recipe declare its own version and validate
        # it after export. Without a range, pass the exact version so cmd_export
        # enforces the recipe hardcodes match (existing behavior).
        version = None if version_range else str(ref.version)
        exported_ref, _ = self._clone_and_export(ref, url, git_ref, loader,
                                                 force_clone, version=version)

        if version_range:
            resolved_version = exported_ref.version
            resolve_prereleases = None  # let VersionRange default apply
            if not version_range.contains(resolved_version, resolve_prereleases):
                raise ConanException(
                    f"Requirement '{ref}' with range '{version_range}' does not accept "
                    f"the version '{resolved_version}' declared by the recipe at "
                    f"git remote '{url}'")
            output.info(f"  resolved version: {resolved_version} (in range {version_range})")
            require.ref.version = resolved_version
        elif exported_ref.version != ref.version:  # It must match
            raise ConanException(f"{node} requires '{ref}', but the recipe in git "
                                 f"remote '{url}' creates '{exported_ref}'). "
                                 f"Check the requirement 'git' argument.")

        # Recipe revision is the git commit SHA (revision_mode='scm' forced during export)
        require.ref.revision = exported_ref.revision

    def _clone_and_export(self, ref, url, git_ref, loader, force_clone, version=None):
        key = f"{url}:{git_ref or ''}"
        h = hashlib.md5(key.encode()).hexdigest()[:12]
        clone_folder =  os.path.join(self._clones_base, h)
        # Leftover from a previous run interrupted mid-clone/checkout: discard it
        remove_if_dirty(clone_folder)
        if force_clone and os.path.exists(clone_folder):
            # Incremental update of the existing clone is much cheaper than a full re-clone
            if not self._do_update(url, git_ref, clone_folder):
                rmdir(clone_folder)
        if not os.path.exists(clone_folder):
            self._do_clone(url, git_ref, clone_folder)
        conanfile_path = os.path.join(clone_folder, "conanfile.py")
        if not os.path.exists(conanfile_path):
            at_ref = f" (ref '{git_ref}')" if git_ref else ""
            # Do not keep a clone without a recipe: it would be reused by later runs, even
            # after the upstream repo adds the conanfile.py
            rmdir(clone_folder)
            raise ConanException(f"conanfile.py not found at root of git repo '{url}'{at_ref}. "
                                 "The local clone was discarded, so a new install will clone "
                                 "the repository again")

        # Hooks are intentionally skipped: git= is aimed at open-source /
        # community workflows that pull recipes straight from public github.com
        # repos, not at organizations that rely on pre/post_export hooks for
        # policy, signing or scanning.
        class _NoopHooks:
            def execute(self, *a, **kw): pass

        from conan.internal.model.conf import ConfDefinition
        # Force revision_mode='scm' → recipe revision = git commit SHA. Enables
        # lockfile reproducibility even against moving branches.
        # no remotes, no lockfile, as python-requires are not supported now
        return cmd_export(loader, self._cache, _NoopHooks(), ConfDefinition(), conanfile_path,
                          ref.name, version, ref.user, ref.channel, revision_mode_scm=True)

    @staticmethod
    def _run_git(argv):
        # argv-form; never shell=True — keeps refs/URLs with metachars intact
        proc = subprocess.run(argv, capture_output=True, text=True)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    @staticmethod
    def _do_update(url, git_ref, clone_folder):
        """Fast-forwards an existing clone to the current remote state of git_ref (or of the
        default branch HEAD). Returns False if it fails, so the caller can re-clone from scratch.
        """
        if git_ref and re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", git_ref):
            return True # A full commit SHA is immutable: the existing clone already has it
        output = ConanOutput()
        _run_git = GitRemotesResolver._run_git
        with set_dirty_context_manager(clone_folder):
            output.info(f"Fetching updates from git repository '{url}'...")
            # The ref was validated, it is a single name that cannot be parsed as an option
            ret, _ = _run_git(["git", "-C", clone_folder, "fetch", "origin", git_ref or "HEAD"])
            if ret != 0:
                return False
            ret, _ = _run_git(["git", "-C", clone_folder, "checkout", "--force", "--detach",
                               "FETCH_HEAD"])
            return ret == 0

    @staticmethod
    def _do_clone(url, git_ref, clone_folder):
        output = ConanOutput()
        os.makedirs(clone_folder, exist_ok=True)
        # dirty marker: if the process is interrupted mid-clone/checkout, the
        # next run detects the marker via remove_if_dirty and starts fresh
        with set_dirty_context_manager(clone_folder):
            output.info(f"Cloning git repository '{url}'...")
            ret, out = GitRemotesResolver._run_git(["git", "clone", url, clone_folder])
            if ret != 0:
                raise ConanException(f"git clone failed for '{url}':\n{out}")
            if git_ref:
                output.info(f"Checking out git ref '{git_ref}'...")
                ret, out = GitRemotesResolver._run_git(["git", "-C", clone_folder, "checkout",
                                                        git_ref])
                if ret != 0:
                    raise ConanException(f"git checkout '{git_ref}' failed for '{url}':\n{out}")
