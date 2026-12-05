#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reclaim disk space left behind by repeated Salt state runs.

Every versioned install in this repo (``/usr/local/<tool>/<version>``) keeps
the old versions on disk. This script keeps the newest N versions of each tool
(default 5) and removes the rest. It also prunes the Salt download cache
(``extrn_files``) and the apt package cache.

Dry run is the default: nothing is deleted unless ``--apply`` is given, and
``--apply`` requires root.

A version directory is never removed when it is
  * the target of a symlink in /usr/local/bin, a docker cli-plugins dir, or a
    ``current`` link inside the tool's own install dir,
  * the version pinned in the module's defaults.yaml or in the pillar,
  * the installed deb version (tools installed from a cached .deb),
  * used by a running process (exe, cwd, cmdline, environ, mapped files).
A tool with no identifiable active version is skipped and reported.

Only the directories listed in TOOLS are touched. Each entry comes from an
install.sls in this repo (scripts/test_prune_versions.py checks that). Windows
is never touched; on WSL2 the script prints the follow-up commands only.

Usage:
    prune-versions                 # dry run, keep 5
    prune-versions --keep 3        # dry run, keep 3
    sudo prune-versions --apply    # delete
Exit codes: 0 ok, 1 a deletion failed, 2 bad usage, 3 --apply without root.
"""
import argparse
import collections
import logging
import os
import re
import shutil
import subprocess
import sys
import time

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

LOG = logging.getLogger("prune-versions")

DEFAULT_KEEP = 5
DEFAULT_PILLAR_DIR = "/srv/pillar"
DEFAULT_LOG_FILE = "/var/log/prune-versions.log"
SALT_EXTRN_FILES = "/var/cache/salt/minion/extrn_files"
APT_ARCHIVES = "/var/cache/apt/archives"
# Directories that hold symlinks to the active binaries.
LINK_DIRS = (
    "/usr/local/bin",
    "/usr/local/sbin",
    "/usr/local/lib/docker/cli-plugins",
    "/usr/libexec/docker/cli-plugins",
)
# Cached downloads younger than this may belong to a state run in progress.
CACHE_MIN_AGE_SECONDS = 3600

VERSION_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)(?:[-+~](.+))?$")
VERSION_TOKEN_RE = re.compile(r"[vV]?(\d+(?:\.\d+)+)")


class Tool(collections.namedtuple(
        "Tool", "name root sub module dkey dpkg src_hint")):
    """One versioned install managed by a state in this repo.

    root     directory that holds the version directories (or ``sub`` below it)
    sub      subdirectory between root and the version directory, or ""
    module   state directory that pins the version
    dkey     dotted path of the version in defaults.yaml (first segment is the
             top-level key that map.jinja merges with the pillar)
    dpkg     deb package whose installed version is the active one, or ""
    src_hint text that must appear in the module sources (consistency test)
    """

    @property
    def versions_dir(self):
        return os.path.join(self.root, self.sub) if self.sub else self.root


def _t(name, root, module, dkey, sub="", dpkg="", src_hint=None):
    return Tool(name, root, sub, module, dkey, dpkg, src_hint or root)


# Allowlist: one entry per versioned directory created by an install.sls here.
# Deliberately absent: /opt/kata, /opt/strands, /opt/agentgateway/cache, the
# containerd/nerdctl data under /var/lib, and anything no state in this repo
# creates (for example /usr/local/buildkit).
TOOLS = (
    _t("aws-cli", "/usr/local/aws-cli", "aws/cli", "awscliv2.version", sub="v2"),
    _t("aws-sam-cli", "/usr/local/aws-sam-cli", "aws/samcli", "samcli.version"),
    _t("aws-nuke", "/usr/local/aws-nuke", "aws/nuke", "aws_nuke.version"),
    _t("eksctl", "/usr/local/eksctl", "aws/eksctl", "eksctl.version"),
    _t("aws-signing-helper", "/usr/local/aws-signing-helper",
       "aws/iamrolesanywhere/ca", "ira.signing_helper.version"),
    _t("argocd", "/usr/local/argocd", "argo/cd/cli", "argocd.version"),
    _t("argo", "/usr/local/argo", "argo/workflows/cli", "argo.version"),
    _t("cilium", "/usr/local/cilium", "cilium/cli", "cilium.version"),
    _t("hubble", "/usr/local/hubble", "cilium/hubble", "hubble.version"),
    _t("cloud-hypervisor", "/usr/local/cloud-hypervisor",
       "cloud-hypervisor/cloud-hypervisor", "cloud_hypervisor.version"),
    _t("crossplane", "/usr/local/crossplane", "crossplane/cli",
       "crossplane.version"),
    _t("firecracker", "/usr/local/firecracker", "firecracker-microvm/firecracker",
       "firecracker.version"),
    _t("fission", "/usr/local/fission", "fission/cli", "fission.version"),
    _t("fluxcd", "/usr/local/fluxcd", "fluxcd/cli", "fluxcd.version"),
    _t("go", "/usr/local/go", "go/sdk", "go.version"),
    _t("gotask", "/usr/local/gotask", "go-task/cli", "gotask.version"),
    _t("glab", "/usr/local/glab", "gitlab/cli", "glab.version"),
    _t("antigravity", "/usr/local/antigravity", "google/antigravity/cli",
       "antigravity.version"),
    _t("hcloud", "/usr/local/hetzner", "hetzner/cli", "hcloud.version"),
    _t("istio", "/usr/local/istio", "istio/cli", "istio.version"),
    _t("azure-kubelogin", "/usr/local/azure-kubelogin",
       "kubernetes/azure/kubelogin", "azurekubelogin.version"),
    _t("bom", "/usr/local/bom", "kubernetes/bom", "bom.version"),
    _t("helm", "/usr/local/helm", "kubernetes/helm", "helm.version"),
    _t("k9s", "/usr/local/k9s", "kubernetes/k9s", "k9s.version"),
    _t("kind", "/usr/local/kind", "kubernetes/kind", "kind.version"),
    _t("kubestack", "/usr/local/kubestack", "kubernetes/kubestack",
       "kubestack.version"),
    _t("kustomize", "/usr/local/kustomize", "kubernetes/kustomize",
       "kustomize.version"),
    _t("kyverno", "/usr/local/kyverno", "kyverno/cli", "kyverno.version"),
    _t("multica", "/usr/local/multica", "multica/cli", "multica.version"),
    _t("nerdctl", "/usr/local/nerdctl", "containerd/nerdctl", "nerdctl.version"),
    _t("nuclio", "/usr/local/nuclio", "nuclio/cli", "nuctl.version"),
    _t("nvm", "/usr/local/nvm", "nvm/cli", "nvm.version"),
    _t("oh-my-pi", "/usr/local/oh-my-pi", "oh-my-pi/cli", "omp.version"),
    _t("opa", "/usr/local/open-policy-agent", "openpolicyagent/cli",
       "opa.version"),
    _t("opencost", "/usr/local/opencost", "opencost/cli", "opencost.version"),
    _t("openfaas", "/usr/local/openfaas", "openfaas/cli", "openfaas.version"),
    _t("oslo", "/usr/local/oslo", "openslo/oslo/cli", "oslo.version"),
    _t("pixie", "/usr/local/pixie", "pixie/cli", "pixie.version"),
    _t("prek", "/usr/local/prek", "prek/cli", "prek.version"),
    _t("prometheus", "/usr/local/prometheus", "prometheus/cli",
       "prometheus.version"),
    _t("pulumi", "/usr/local/pulumi", "pulumi/cli", "pulumi.version"),
    _t("scaleway", "/usr/local/scaleway", "scaleway/cli", "scw.version"),
    _t("scorecard", "/usr/local/scorecard", "scorecard/cli",
       "scorecard.version"),
    _t("sloth", "/usr/local/sloth", "sloth/cli", "sloth.version"),
    _t("sops", "/usr/local/sops", "sops/cli", "sops.version"),
    _t("terraform-docs", "/usr/local/terraform-docs", "terraform-docs/cli",
       "terraform_docs.version"),
    _t("terragrunt", "/usr/local/terragrunt", "terragrunt/cli",
       "terragrunt.version"),
    _t("gitops", "/usr/local/gitops", "weave/gitops/cli", "gitops.version"),
    _t("flamingo", "/usr/local/flamingo", "weave/flamingo/cli",
       "flamingo.version"),
    _t("yq", "/usr/local/yq", "yq/cli", "yq.version"),
    _t("agentgateway", "/usr/local/agentgateway", "agentgateway",
       "agentgateway.version"),
    # agentgateway runtimes: version dirs under runtime_dir, symlinked by
    # <runtime_dir>/uv/uv and <runtime_dir>/node/bin. The cache dir is not listed.
    _t("agentgateway-uv", "/opt/agentgateway/uv", "agentgateway",
       "agentgateway.runtimes.uv.version", src_hint="/opt/agentgateway"),
    _t("agentgateway-node", "/opt/agentgateway/node", "agentgateway",
       "agentgateway.runtimes.node.version", src_hint="/opt/agentgateway"),
    # <root>/versions/<version> layout.
    _t("aidlc", "/usr/local/aidlc", "aidlc/cli", "aidlc.version",
       sub="versions"),
    _t("kirocli", "/usr/local/kirocli", "kiro/cli", "kirocli.version",
       sub="versions"),
    _t("uv", "/usr/local/uv", "uv/cli", "uv.version", sub="versions"),
    _t("goose", "/usr/local/goose", "goose/cli", "goose.version",
       sub="versions"),
    _t("bun", "/usr/local/bun", "bun/cli", "bun.version", sub="versions"),
    _t("codegraph", "/usr/local/codegraph", "codegraph/cli",
       "codegraph.version", sub="versions"),
    _t("strands-box", "/usr/local/strands-box", "strands/box",
       "strands.box.version", sub="versions"),
    _t("docker-scout", "/usr/local/docker-scout", "docker",
       "docker.scout_plugin.version", sub="versions"),
    # Cached .deb downloads: the active version is the installed package.
    _t("gh", "/usr/local/gh", "github/cli", "githubcli.version", dpkg="gh"),
    _t("trivy", "/usr/local/trivy", "aquasecurity/trivy", "trivy.version",
       dpkg="trivy"),
    _t("bleachbit", "/usr/local/bleachbit", "bleachbit/cli",
       "bleachbit.version", dpkg="bleachbit"),
)


# --------------------------------------------------------------------------
# Version handling
# --------------------------------------------------------------------------
def parse_version(text):
    """Return a sortable key for a version string, or None if not a version.

    ``v1.6.2`` and ``1.6.2`` give the same key, ``1.10`` sorts above ``1.9``,
    ``1.0`` equals ``1.0.0``, and a pre-release sorts below its release.
    """
    match = VERSION_RE.match(str(text).strip())
    if not match:
        return None
    nums = [int(n) for n in match.group(1).split(".")]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    pre = match.group(2)
    if pre is None:
        return (tuple(nums), 1, ())
    ids = []
    for part in re.split(r"[.\-_+]", pre):
        if part.isdigit():
            ids.append((0, int(part), ""))
        elif part:
            ids.append((1, 0, part))
    return (tuple(nums), 0, tuple(ids))


def human(num):
    size = float(num)
    for unit in ("B", "K", "M", "G", "T"):
        if size < 1024 or unit == "T":
            return f"{size:.0f}{unit}" if unit == "B" else f"{size:.2f}{unit}"
        size /= 1024
    return f"{num}B"


def tree_size(path):
    """Disk usage of a file or tree, counting hardlinked files once."""
    seen = set()
    total = 0
    try:
        stack = [path]
        while stack:
            cur = stack.pop()
            st = os.lstat(cur)
            if (st.st_dev, st.st_ino) in seen and not os.path.isdir(cur):
                continue
            seen.add((st.st_dev, st.st_ino))
            total += st.st_blocks * 512
            if os.path.isdir(cur) and not os.path.islink(cur):
                with os.scandir(cur) as it:
                    stack.extend(e.path for e in it)
    except OSError as exc:
        LOG.debug("size error %s: %s", path, exc)
    return total


# --------------------------------------------------------------------------
# Pinned versions (defaults.yaml + pillar)
# --------------------------------------------------------------------------
def read_yaml(path):
    if yaml is None:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except (OSError, yaml.YAMLError) as exc:
        LOG.debug("cannot read %s: %s", path, exc)
        return None


def dig(data, parts):
    for part in parts:
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def deep_merge(base, other):
    for key, val in other.items():
        if isinstance(val, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], val)
        else:
            base[key] = val
    return base


def load_pillar(pillar_dir):
    """Merge every plain-YAML .sls under pillar_dir. Templated ones are skipped."""
    merged = {}
    if not pillar_dir or not os.path.isdir(pillar_dir):
        return merged
    for fname in sorted(os.listdir(pillar_dir)):
        if not fname.endswith(".sls") or fname == "top.sls":
            continue
        data = read_yaml(os.path.join(pillar_dir, fname))
        if isinstance(data, dict):
            deep_merge(merged, data)
        else:
            LOG.warning("pillar file %s not read as YAML; its pins are ignored",
                        fname)
    return merged


def pillar_prefix(repo, module):
    """First pillar path map.jinja reads, e.g. ``aws:cli``."""
    try:
        with open(os.path.join(repo, module, "map.jinja"), encoding="utf-8") as fh:
            match = re.search(r"pillar\.get'\]\('([^']+)'", fh.read())
    except OSError:
        return None
    return match.group(1).split(":") if match else None


def pinned_versions(repo, pillar, tool):
    """Versions that defaults.yaml and the pillar pin for this tool."""
    found = []
    parts = tool.dkey.split(".")
    defaults = read_yaml(os.path.join(repo, tool.module, "defaults.yaml"))
    val = dig(defaults, parts)
    if val is not None:
        found.append(str(val))
    prefix = pillar_prefix(repo, tool.module)
    if prefix:
        val = dig(pillar, prefix + parts[1:])
        if val is not None:
            found.append(str(val))
    return found


def all_pinned_tokens(repo, pillar):
    """Every version-looking scalar in any defaults.yaml or in the pillar."""
    tokens = set()

    def walk(node):
        if isinstance(node, dict):
            for val in node.values():
                walk(val)
        elif isinstance(node, list):
            for val in node:
                walk(val)
        elif isinstance(node, (str, int, float)) and not isinstance(node, bool):
            text = str(node).strip()
            if VERSION_TOKEN_RE.fullmatch(text):
                tokens.add(text.lstrip("vV"))

    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames
                       if d not in (".git", ".worktrees", ".agents")]
        if "defaults.yaml" in filenames:
            walk(read_yaml(os.path.join(dirpath, "defaults.yaml")))
    walk(pillar)
    return tokens


# --------------------------------------------------------------------------
# Active-version detection
# --------------------------------------------------------------------------
def version_of(tool, path):
    """Version dir name if ``path`` lies inside one of this tool's version dirs."""
    base = tool.versions_dir.rstrip("/") + "/"
    if not path.startswith(base):
        return None
    return path[len(base):].split("/", 1)[0] or None


def symlink_hops(link_dirs, extra_dirs):
    """For every symlink, the list of path strings along its chain."""
    chains = []
    seen = set()
    for directory in list(link_dirs) + list(extra_dirs):
        try:
            entries = os.listdir(directory)
        except OSError:
            continue
        for entry in entries:
            link = os.path.join(directory, entry)
            if link in seen or not os.path.islink(link):
                continue
            seen.add(link)
            hops = []
            cur = link
            for _ in range(10):
                try:
                    target = os.readlink(cur)
                except OSError:
                    break
                cur = os.path.normpath(os.path.join(os.path.dirname(cur), target))
                hops.append(cur)
                if not os.path.islink(cur):
                    break
            try:
                hops.append(os.path.realpath(link))
            except OSError:
                pass
            chains.append(hops)
    return chains


def process_paths():
    """Path strings used by running processes. Unreadable processes are skipped."""
    paths = set()
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return paths
    for pid in pids:
        base = f"/proc/{pid}"
        for link in ("exe", "cwd"):
            try:
                paths.add(os.readlink(f"{base}/{link}").replace(" (deleted)", ""))
            except OSError:
                pass
        for name in ("cmdline", "environ"):
            try:
                with open(f"{base}/{name}", "rb") as fh:
                    blob = fh.read(1 << 20)
            except OSError:
                continue
            for item in blob.split(b"\0"):
                text = item.decode("utf-8", "replace")
                if "/" in text:
                    # environ items look like KEY=/path:/other
                    for piece in re.split(r"[=:\s]", text):
                        if piece.startswith("/"):
                            paths.add(piece)
        try:
            with open(f"{base}/maps", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    idx = line.find("/")
                    if idx != -1:
                        paths.add(line[idx:].strip().replace(" (deleted)", ""))
        except OSError:
            pass
    return paths


def salt_run_active():
    """True if a salt-call state run (not this script) is running."""
    me = os.getpid()
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return False
    for pid in pids:
        if int(pid) == me:
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                args = fh.read().split(b"\0")
        except OSError:
            continue
        text = " ".join(a.decode("utf-8", "replace") for a in args)
        if re.search(r"(^|/)salt-call\b", text) and re.search(
                r"\b(state\.|highstate)", text):
            return True
    return False


def dpkg_version(package):
    try:
        out = subprocess.run(
            ["dpkg-query", "-W", "-f=${db:Status-Abbrev} ${Version}", package],
            capture_output=True, text=True, check=False, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    status, _, version = out.stdout.partition(" ")
    if not status.strip().startswith("ii"):
        return None
    match = re.match(r"^(?:\d+:)?(\d+(?:\.\d+)*)", version.strip())
    return match.group(1) if match else None


class Context:
    """Everything the planner reads from the machine. Tests replace it."""

    def __init__(self, repo, pillar, link_dirs=LINK_DIRS, proc_paths=None,
                 dpkg=dpkg_version):
        self.repo = repo
        self.pillar = pillar
        self.link_dirs = link_dirs
        self.dpkg = dpkg
        self._proc_paths = proc_paths
        self._chains = None
        self._tools = ()

    def set_tools(self, tools):
        self._tools = tools
        self._chains = None

    @property
    def proc_paths(self):
        if self._proc_paths is None:
            self._proc_paths = process_paths()
        return self._proc_paths

    @property
    def chains(self):
        if self._chains is None:
            extra = []
            for tool in self._tools:
                extra.append(tool.root)
                extra.append(tool.versions_dir)
            self._chains = symlink_hops(self.link_dirs, sorted(set(extra)))
        return self._chains


# --------------------------------------------------------------------------
# Planning
# --------------------------------------------------------------------------
class Plan:
    def __init__(self, tool):
        self.tool = tool
        self.keep = []        # (name, why)
        self.remove = []      # (name, path, size)
        self.unrecognised = []
        self.skipped = None   # reason string if the tool is skipped
        self.absent = False

    @property
    def reclaim(self):
        return sum(size for _, _, size in self.remove)


def plan_tool(tool, ctx, keep_count):
    plan = Plan(tool)
    vdir = tool.versions_dir
    if not os.path.isdir(vdir):
        plan.absent = True
        return plan
    candidates = {}  # version key -> [dir names]
    for entry in sorted(os.listdir(vdir)):
        path = os.path.join(vdir, entry)
        key = parse_version(entry)
        if os.path.islink(path) or not os.path.isdir(path):
            continue  # current, bin, helper scripts: not version dirs
        if key is None:
            plan.unrecognised.append(entry)
            continue
        candidates.setdefault(key, []).append(entry)
    if not candidates:
        return plan

    protected = collections.defaultdict(list)  # key -> reasons

    def protect(name, why):
        key = parse_version(name)
        if key is not None:
            protected[key].append(why)

    for chain in ctx.chains:
        for hop in chain:
            name = version_of(tool, hop)
            if name:
                protect(name, "symlink")
    for path in ctx.proc_paths:
        name = version_of(tool, path)
        if name:
            protect(name, "running process")
    for pin in pinned_versions(ctx.repo, ctx.pillar, tool):
        protect(pin, "pinned")
    if tool.dpkg:
        installed = ctx.dpkg(tool.dpkg)
        if installed:
            protect(installed, "installed package")

    active = [k for k in protected if k in candidates]
    if not active:
        plan.skipped = ("no active version identified (no symlink, pin, "
                        "package or process points at an existing version dir)")
        return plan

    ordered = sorted(candidates, reverse=True)
    newest = set(ordered[:keep_count])
    for key in ordered:
        names = candidates[key]
        if key in protected:
            why = "active: " + ", ".join(sorted(set(protected[key])))
        elif key in newest:
            why = "newest"
        else:
            why = None
        for name in names:
            if why:
                plan.keep.append((name, why))
            else:
                path = os.path.join(vdir, name)
                plan.remove.append((name, path, tree_size(path)))
    return plan


def remove_tree(tool, path):
    """Delete one version dir after re-checking it is where it should be."""
    real_parent = os.path.realpath(os.path.dirname(path))
    if real_parent != os.path.realpath(tool.versions_dir):
        raise RuntimeError(f"{path} is outside {tool.versions_dir}")
    if os.path.islink(path) or not os.path.isdir(path):
        raise RuntimeError(f"{path} is not a plain directory")
    shutil.rmtree(path)


# --------------------------------------------------------------------------
# Salt cache and apt
# --------------------------------------------------------------------------
def plan_salt_cache(root, tokens, now, min_age=CACHE_MIN_AGE_SECONDS):
    """Cached downloads whose path names only versions that nothing pins."""
    stale = []
    kept_unversioned = 0
    if not os.path.isdir(root):
        return stale, kept_unversioned
    real_root = os.path.realpath(root)
    alt = "|".join(re.escape(t) for t in sorted(tokens, key=len, reverse=True))
    pinned_re = re.compile(
        r"(?<![\d.])[vV]?(?:%s)(?!\d)(?!\.\d)" % alt) if alt else None
    for dirpath, _dirnames, filenames in os.walk(root):
        for fname in filenames:
            path = os.path.join(dirpath, fname)
            rel = os.path.relpath(path, root)
            if os.path.islink(path) or not os.path.realpath(path).startswith(
                    real_root + os.sep):
                continue
            if not VERSION_TOKEN_RE.search(rel):
                kept_unversioned += 1
                continue
            if pinned_re and pinned_re.search(rel):
                continue
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if now - st.st_mtime < min_age:
                continue
            stale.append((path, st.st_blocks * 512))
    return stale, kept_unversioned


def apt_cache_size():
    if not os.path.isdir(APT_ARCHIVES):
        return 0
    total = 0
    for name in os.listdir(APT_ARCHIVES):
        if name.endswith(".deb"):
            total += tree_size(os.path.join(APT_ARCHIVES, name))
    return total


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def detect_repo(arg):
    if arg:
        return arg
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.isfile(os.path.join(here, "top.sls")):
        return here
    return "/srv/salt"


def is_wsl():
    try:
        with open("/proc/version", encoding="utf-8") as fh:
            return "microsoft" in fh.read().lower()
    except OSError:
        return False


def parse_args(argv):
    p = argparse.ArgumentParser(
        description="Keep the newest N versions of each versioned install, "
                    "prune the Salt download cache and the apt cache. "
                    "Dry run unless --apply.")
    p.add_argument("--apply", action="store_true",
                   help="delete (default is a dry run); requires root")
    p.add_argument("--keep", type=int, default=DEFAULT_KEEP,
                   help="versions to keep per tool (default %(default)s)")
    p.add_argument("--tool", action="append", default=[], metavar="NAME",
                   help="limit install-dir pruning to this tool (repeatable)")
    p.add_argument("--no-install-dirs", action="store_true",
                   help="skip the versioned install dirs")
    p.add_argument("--no-salt-cache", action="store_true",
                   help="skip %s" % SALT_EXTRN_FILES)
    p.add_argument("--no-apt", action="store_true",
                   help="skip apt-get clean/autoclean")
    p.add_argument("--repo", help="Salt file root with the defaults.yaml files "
                   "(default: this script's repo, else /srv/salt)")
    p.add_argument("--pillar-dir", default=DEFAULT_PILLAR_DIR)
    p.add_argument("--log-file", default=DEFAULT_LOG_FILE,
                   help="append the --apply summary here (default %(default)s)")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    if args.keep < 1:
        p.error("--keep must be at least 1")
    names = {t.name for t in TOOLS}
    unknown = [n for n in args.tool if n not in names]
    if unknown:
        p.error("unknown tool(s): %s (known: %s)" % (
            ", ".join(unknown), ", ".join(sorted(names))))
    return args


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")
    if yaml is None:
        print("error: PyYAML is required (apt install python3-yaml)",
              file=sys.stderr)
        return 2
    if args.apply and os.geteuid() != 0:
        print("error: --apply needs root (run with sudo)", file=sys.stderr)
        return 3
    if args.apply and salt_run_active():
        print("error: a salt-call state run is in progress; try again later",
              file=sys.stderr)
        return 1

    repo = detect_repo(args.repo)
    pillar = load_pillar(args.pillar_dir)
    mode = "APPLY" if args.apply else "DRY RUN (nothing is deleted)"
    out = [f"prune-versions: {mode}, keep {args.keep}, repo {repo}"]
    if os.geteuid() != 0:
        out.append("note: not root, so other users' processes are invisible; "
                   "run with sudo for a complete in-use check")

    errors = 0
    freed = 0
    reclaimable = 0

    if not args.no_install_dirs:
        tools = [t for t in TOOLS if not args.tool or t.name in args.tool]
        ctx = Context(repo, pillar)
        ctx.set_tools(tools)
        out.append("")
        out.append("Install dirs")
        for tool in tools:
            plan = plan_tool(tool, ctx, args.keep)
            if plan.absent or not (plan.keep or plan.remove or plan.skipped):
                continue
            if plan.skipped:
                out.append(f"  {tool.name}: SKIPPED, {plan.skipped}")
                continue
            kept = ", ".join(f"{n} ({w})" for n, w in plan.keep) or "-"
            out.append(f"  {tool.name}: keep {kept}")
            for entry in plan.unrecognised:
                out.append(f"    ignored (not a version name): {entry}")
            for name, path, size in plan.remove:
                if args.apply:
                    try:
                        remove_tree(tool, path)
                        out.append(f"    removed {path} ({human(size)})")
                        freed += size
                    except (OSError, RuntimeError) as exc:
                        errors += 1
                        out.append(f"    FAILED {path}: {exc}")
                else:
                    out.append(f"    would remove {path} ({human(size)})")
                    reclaimable += size

    if not args.no_salt_cache:
        tokens = all_pinned_tokens(repo, pillar)
        stale, unversioned = plan_salt_cache(SALT_EXTRN_FILES, tokens,
                                             time.time())
        total = sum(size for _, size in stale)
        out.append("")
        out.append(f"Salt cache {SALT_EXTRN_FILES}: {len(stale)} stale "
                   f"file(s), {human(total)} "
                   f"({unversioned} unversioned file(s) kept)")
        if args.apply:
            for path, size in stale:
                try:
                    os.remove(path)
                    freed += size
                except OSError as exc:
                    errors += 1
                    out.append(f"    FAILED {path}: {exc}")
            # drop directories left empty, but never extrn_files itself
            for dirpath, _d, _f in os.walk(SALT_EXTRN_FILES, topdown=False):
                if dirpath != SALT_EXTRN_FILES:
                    try:
                        os.rmdir(dirpath)
                    except OSError:
                        pass
        else:
            reclaimable += total
            if args.verbose:
                for path, size in stale:
                    out.append(f"    would remove {path} ({human(size)})")

    if not args.no_apt:
        size = apt_cache_size()
        out.append("")
        out.append(f"apt cache {APT_ARCHIVES}: {human(size)} of .deb files")
        if args.apply and shutil.which("apt-get"):
            for sub in ("clean", "autoclean"):
                res = subprocess.run(["apt-get", "-y", sub],
                                     capture_output=True, text=True,
                                     check=False)
                if res.returncode != 0:
                    errors += 1
                    out.append(f"    FAILED apt-get {sub}: {res.stderr.strip()}")
            freed += size - apt_cache_size()
        else:
            reclaimable += size

    out.append("")
    summary = ""
    if args.apply:
        summary = (f"Summary: freed {human(freed)}, {errors} error(s), "
                   f"keep {args.keep}")
        out.append(summary)
        if is_wsl():
            out.append("WSL2: the Windows disk file does not shrink by itself. "
                       "Run 'sudo fstrim -av' here, then compact the VHD from "
                       "Windows. See docs/WSL2.md.")
    else:
        out.append(f"Summary: {human(reclaimable)} reclaimable. "
                   "Re-run with --apply (as root) to delete.")
    text = "\n".join(out)
    print(text)
    if args.apply:
        try:
            with open(args.log_file, "a", encoding="utf-8") as fh:
                fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {summary}\n")
        except OSError as exc:
            print(f"warning: cannot write {args.log_file}: {exc}",
                  file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
