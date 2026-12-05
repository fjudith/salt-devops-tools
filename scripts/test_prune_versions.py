#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scripts/prune-versions.py. Everything runs in a temp dir.

Run: python3 -m unittest scripts/test_prune_versions.py
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location(
    "prune_versions", os.path.join(HERE, "prune-versions.py"))
pv = importlib.util.module_from_spec(spec)
sys.modules["prune_versions"] = pv
spec.loader.exec_module(pv)


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="prune-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)

    def mkversions(self, root, names, sub=""):
        base = os.path.join(root, sub) if sub else root
        for name in names:
            os.makedirs(os.path.join(base, name))
            with open(os.path.join(base, name, "tool"), "w") as fh:
                fh.write("x" * 100)

    def tool(self, name="demo", sub="", dpkg=""):
        root = os.path.join(self.tmp, "usr-local", name)
        return pv.Tool(name, root, sub, "demo/mod", "demo.version", dpkg, root)

    def ctx(self, tool, pinned=None, procs=(), dpkg=lambda _p: None):
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(repo, "demo/mod"), exist_ok=True)
        with open(os.path.join(repo, "demo/mod/defaults.yaml"), "w") as fh:
            fh.write("demo:\n  version: %s\n" % (pinned or "0"))
        with open(os.path.join(repo, "demo/mod/map.jinja"), "w") as fh:
            fh.write("{% set demo = salt['pillar.get']('demo:cli', "
                     "default=defaults['demo'], merge=True) %}\n")
        ctx = pv.Context(repo, {}, link_dirs=(self.bin,),
                         proc_paths=set(procs), dpkg=dpkg)
        ctx.set_tools([tool])
        return ctx

    def plan(self, tool, ctx, keep=5):
        p = pv.plan_tool(tool, ctx, keep)
        return p, sorted(n for n, _, _ in p.remove), sorted(n for n, _ in p.keep)


class VersionSort(unittest.TestCase):
    def test_semantic_not_lexical(self):
        names = ["1.9.0", "1.10.0", "1.2.0", "1.10.1"]
        got = sorted(names, key=pv.parse_version, reverse=True)
        self.assertEqual(got, ["1.10.1", "1.10.0", "1.9.0", "1.2.0"])

    def test_v_prefix_same_version(self):
        self.assertEqual(pv.parse_version("v1.6.2"), pv.parse_version("1.6.2"))
        self.assertGreater(pv.parse_version("v1.10.0"), pv.parse_version("1.9.9"))

    def test_trailing_zero_and_prerelease(self):
        self.assertEqual(pv.parse_version("1.0"), pv.parse_version("1.0.0"))
        self.assertLess(pv.parse_version("2.0.0-rc.1"), pv.parse_version("2.0.0"))
        self.assertLess(pv.parse_version("2.0.0-rc.2"),
                        pv.parse_version("2.0.0-rc.10"))

    def test_non_versions(self):
        for text in ("current", "bin", "latest", "release-v1.2.3", ""):
            self.assertIsNone(pv.parse_version(text))


class PlanLayouts(TmpCase):
    def test_flat_keeps_newest_five_and_removes_rest(self):
        tool = self.tool()
        names = ["1.%d.0" % i for i in range(1, 9)]  # 1.1 .. 1.8
        self.mkversions(tool.root, names)
        os.symlink(os.path.join(tool.root, "1.8.0", "tool"),
                   os.path.join(self.bin, "demo"))
        _, removed, kept = self.plan(tool, self.ctx(tool, pinned="1.8.0"))
        self.assertEqual(removed, ["1.1.0", "1.2.0", "1.3.0"])
        self.assertEqual(kept, ["1.4.0", "1.5.0", "1.6.0", "1.7.0", "1.8.0"])

    def test_lexical_trap_1_10_kept_over_1_9(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.2.0", "1.9.0", "1.10.0"])
        os.symlink(os.path.join(tool.root, "1.10.0", "tool"),
                   os.path.join(self.bin, "demo"))
        _, removed, kept = self.plan(tool, self.ctx(tool, pinned="1.10.0"), keep=2)
        self.assertEqual(removed, ["1.2.0"])
        self.assertEqual(kept, ["1.10.0", "1.9.0"])

    def test_v_prefix_dirs_count_as_one_version(self):
        tool = self.tool()
        self.mkversions(tool.root, ["v1.6.2", "1.6.2", "1.5.0", "1.4.0"])
        os.symlink(os.path.join(tool.root, "1.6.2", "tool"),
                   os.path.join(self.bin, "demo"))
        _, removed, kept = self.plan(tool, self.ctx(tool, pinned="1.6.2"), keep=2)
        self.assertEqual(removed, ["1.4.0"])
        self.assertEqual(kept, ["1.5.0", "1.6.2", "v1.6.2"])

    def test_active_symlink_not_newest_is_kept(self):
        tool = self.tool()
        names = ["1.%d.0" % i for i in range(1, 9)]
        self.mkversions(tool.root, names)
        os.symlink(os.path.join(tool.root, "1.2.0", "tool"),
                   os.path.join(self.bin, "demo"))
        _, removed, kept = self.plan(tool, self.ctx(tool, pinned="1.8.0"))
        self.assertIn("1.2.0", kept)
        self.assertEqual(removed, ["1.1.0", "1.3.0"])

    def test_versions_subdir_layout_and_current_link(self):
        tool = self.tool(sub="versions")
        self.mkversions(tool.root, ["0.1.0", "0.2.0", "0.3.0", "0.4.0"],
                        sub="versions")
        os.symlink(os.path.join(tool.root, "versions", "0.2.0"),
                   os.path.join(tool.root, "current"))
        os.symlink(os.path.join(tool.root, "current", "tool"),
                   os.path.join(self.bin, "demo"))
        p, removed, kept = self.plan(tool, self.ctx(tool, pinned="0.4.0"), keep=2)
        self.assertEqual(removed, ["0.1.0"])
        self.assertEqual(kept, ["0.2.0", "0.3.0", "0.4.0"])
        self.assertTrue(os.path.islink(os.path.join(tool.root, "current")))

    def test_aws_style_v2_current_symlink(self):
        tool = self.tool(sub="v2")
        self.mkversions(tool.root, ["2.1.0", "2.2.0", "2.3.0"], sub="v2")
        os.symlink(os.path.join(tool.root, "v2", "2.1.0"),
                   os.path.join(tool.root, "v2", "current"))
        os.symlink(os.path.join(tool.root, "v2", "current", "tool"),
                   os.path.join(self.bin, "demo"))
        _, removed, kept = self.plan(tool, self.ctx(tool, pinned="2.3.0"), keep=1)
        self.assertEqual(removed, ["2.2.0"])
        self.assertEqual(kept, ["2.1.0", "2.3.0"])

    def test_non_version_entries_never_removed(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.0.0", "2.0.0", "release-1.5"])
        open(os.path.join(tool.root, "helper.py"), "w").close()
        os.symlink(os.path.join(tool.root, "2.0.0", "tool"),
                   os.path.join(self.bin, "demo"))
        p, removed, _ = self.plan(tool, self.ctx(tool, pinned="2.0.0"), keep=1)
        self.assertEqual(removed, ["1.0.0"])
        self.assertEqual(p.unrecognised, ["release-1.5"])


class ActiveVersion(TmpCase):
    def test_running_process_protects_old_version(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.1.0", "1.2.0", "1.3.0", "1.4.0"])
        os.symlink(os.path.join(tool.root, "1.4.0", "tool"),
                   os.path.join(self.bin, "demo"))
        proc = [os.path.join(tool.root, "1.1.0", "tool")]
        _, removed, kept = self.plan(
            tool, self.ctx(tool, pinned="1.4.0", procs=proc), keep=1)
        self.assertIn("1.1.0", kept)
        self.assertEqual(removed, ["1.2.0", "1.3.0"])

    def test_real_process_is_detected(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.1.0", "1.2.0", "1.3.0"])
        sleeper = os.path.join(tool.root, "1.1.0", "sleep")
        shutil.copy("/bin/sleep", sleeper)
        proc = subprocess.Popen([sleeper, "30"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        time.sleep(0.2)
        os.symlink(os.path.join(tool.root, "1.3.0", "tool"),
                   os.path.join(self.bin, "demo"))
        ctx = pv.Context(os.path.join(self.tmp, "repo"), {}, link_dirs=(self.bin,))
        ctx.set_tools([tool])
        _, removed, kept = self.plan(tool, ctx, keep=1)
        self.assertIn("1.1.0", kept)
        self.assertEqual(removed, ["1.2.0"])

    def test_pinned_without_symlink_is_active(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.1.0", "1.2.0", "1.3.0"])
        _, removed, kept = self.plan(tool, self.ctx(tool, pinned="1.1.0"), keep=1)
        self.assertEqual(kept, ["1.1.0", "1.3.0"])
        self.assertEqual(removed, ["1.2.0"])

    def test_pillar_pin_overrides_defaults(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.1.0", "1.2.0", "1.3.0"])
        ctx = self.ctx(tool, pinned="1.3.0")
        ctx.pillar = {"demo": {"cli": {"version": "1.1.0"}}}
        _, removed, kept = self.plan(tool, ctx, keep=1)
        self.assertEqual(kept, ["1.1.0", "1.3.0"])

    def test_unknown_active_version_skips_tool(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.1.0", "1.2.0", "1.3.0"])
        p, removed, _ = self.plan(tool, self.ctx(tool, pinned="9.9.9"), keep=1)
        self.assertEqual(removed, [])
        self.assertIsNotNone(p.skipped)

    def test_dpkg_installed_version_is_active(self):
        tool = self.tool(dpkg="demo")
        self.mkversions(tool.root, ["1.1.0", "1.2.0", "1.3.0"])
        ctx = self.ctx(tool, pinned="1.3.0", dpkg=lambda _p: "1.1.0")
        _, removed, kept = self.plan(tool, ctx, keep=1)
        self.assertEqual(kept, ["1.1.0", "1.3.0"])


class Removal(TmpCase):
    def test_remove_tree_deletes_only_version_dir(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.1.0", "1.2.0"])
        pv.remove_tree(tool, os.path.join(tool.root, "1.1.0"))
        self.assertEqual(os.listdir(tool.root), ["1.2.0"])

    def test_remove_tree_refuses_symlink_and_outside_paths(self):
        tool = self.tool()
        self.mkversions(tool.root, ["1.1.0"])
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(tool.root, "9.9.9"))
        with self.assertRaises(RuntimeError):
            pv.remove_tree(tool, os.path.join(tool.root, "9.9.9"))
        with self.assertRaises(RuntimeError):
            pv.remove_tree(tool, outside)
        self.assertTrue(os.path.isdir(outside))


class SaltCache(TmpCase):
    def test_only_stale_versioned_files_are_selected(self):
        cache = os.path.join(self.tmp, "extrn_files")
        files = {
            "base/h/x/v1.0.0/x_1.0.0.tgz": True,    # stale
            "base/h/x/v1.2.0/x_1.2.0.tgz": False,   # pinned
            "base/h/x/v11.2.0/x_11.2.0.tgz": True,  # 11.2.0 is not 1.2.0
            "base/h/x/latest/index.txt": False,     # no version token
        }
        for rel in files:
            path = os.path.join(cache, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write("x")
            os.utime(path, (1, 1))
        fresh = os.path.join(cache, "base/h/x/v0.5.0/x_0.5.0.tgz")
        os.makedirs(os.path.dirname(fresh))
        open(fresh, "w").close()
        stale, unversioned = pv.plan_salt_cache(cache, {"1.2.0"}, time.time())
        got = sorted(os.path.relpath(p, cache) for p, _ in stale)
        self.assertEqual(got, sorted(r for r, s in files.items() if s))
        self.assertEqual(unversioned, 1)


class AllowlistMatchesRepo(unittest.TestCase):
    """Every TOOLS entry must come from a state in this repo."""

    def test_each_tool_is_managed_by_a_state(self):
        names = [t.name for t in pv.TOOLS]
        self.assertEqual(len(names), len(set(names)))
        for tool in pv.TOOLS:
            moddir = os.path.join(ROOT, tool.module)
            self.assertTrue(os.path.isfile(os.path.join(moddir, "init.sls")),
                            tool.module)
            text = ""
            for fname in os.listdir(moddir):
                if fname.endswith((".sls", ".yaml", ".jinja")):
                    with open(os.path.join(moddir, fname), encoding="utf-8") as fh:
                        text += fh.read()
            self.assertIn(tool.src_hint, text, tool.name)
            defaults = pv.read_yaml(os.path.join(moddir, "defaults.yaml"))
            self.assertIsNotNone(pv.dig(defaults, tool.dkey.split(".")),
                                 "%s: %s" % (tool.name, tool.dkey))

    def test_excluded_paths_not_listed(self):
        roots = [t.root for t in pv.TOOLS]
        for bad in ("/usr/local/buildkit", "/opt/kata", "/opt/strands",
                    "/opt/agentgateway/cache", "/var/lib/containerd",
                    "/var/lib/nerdctl", "/var/lib/docker", "/var/cache/salt"):
            for root in roots:
                self.assertFalse(root == bad or root.startswith(bad + "/"),
                                 root)


class Cli(TmpCase):
    def test_apply_requires_root(self):
        if os.geteuid() == 0:
            self.skipTest("running as root")
        self.assertEqual(pv.main(["--apply"]), 3)

    def test_keep_must_be_positive(self):
        with self.assertRaises(SystemExit):
            pv.parse_args(["--keep", "0"])


if __name__ == "__main__":
    unittest.main()
