#!/usr/bin/env python3
"""Single source of truth for the RACER3D version (rule: 0.1.x).

The repository-root VERSION file holds the version (e.g. "0.1.0").
This script propagates it into the files Godot reads:

  * project.godot        application/config/version
  * export_presets.cfg   macOS short/version, Windows file/product version

Usage:
  python3 tools/sync_version.py                 sync VERSION into the project files
  python3 tools/sync_version.py --check         exit 1 if the project files are out of sync
  python3 tools/sync_version.py --set 0.1.1     bump VERSION, then sync
  python3 tools/sync_version.py --version 0.1.2 sync one explicit version WITHOUT touching VERSION
                                                 (used by CI workflow_dispatch builds)

When running under GitHub Actions (GITHUB_OUTPUT set) it also writes
`version=<v>` and `tag=v<v>` outputs.
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATTERN = re.compile(r"^0\.1\.[0-9]+$")
VERSION_FILE = os.path.join(ROOT, "VERSION")
PROJECT_FILE = os.path.join(ROOT, "project.godot")
PRESETS_FILE = os.path.join(ROOT, "export_presets.cfg")


def fail(msg):
    print("sync_version: ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def read_version():
    try:
        with open(VERSION_FILE) as f:
            return f.read().strip()
    except OSError as e:
        fail("cannot read VERSION: %s" % e)


def check_format(v):
    if not PATTERN.match(v):
        fail("version %r does not follow the 0.1.x rule (expected 0.1.<patch>)" % v)


def render_project(version):
    with open(PROJECT_FILE) as f:
        s = f.read()
    new, n = re.subn(r'(?m)^config/version="[^"]*"$', 'config/version="%s"' % version, s)
    if n != 1:
        fail("project.godot: expected exactly one config/version line, found %d" % n)
    return new


def render_presets(version):
    with open(PRESETS_FILE) as f:
        s = f.read()
    winver = version + ".0" if version.count(".") == 2 else version
    replacements = {
        "application/short_version": version,   # macOS CFBundleShortVersionString
        "application/version": version,         # macOS CFBundleVersion
        "application/file_version": winver,     # Windows FILEVERSION
        "application/product_version": winver,  # Windows PRODUCTVERSION
        "application/product_name": "RACER3D",
        "application/file_description": "RACER3D GT Sprint",
    }
    for key, val in replacements.items():
        pat = re.compile(r'(?m)^%s="[^"]*"$' % re.escape(key))
        if pat.search(s):
            s = pat.sub('%s="%s"' % (key, val), s)
    return s


def changed_files(version):
    with open(PROJECT_FILE) as f:
        proj_old = f.read()
    with open(PRESETS_FILE) as f:
        pres_old = f.read()
    return (
        (PROJECT_FILE, proj_old, render_project(version)),
        (PRESETS_FILE, pres_old, render_presets(version)),
    )


def write_outputs(version):
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as f:
            f.write("version=%s\n" % version)
            f.write("tag=v%s\n" % version)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="verify project files match VERSION")
    ap.add_argument("--set", metavar="VERSION", help="write VERSION then sync")
    ap.add_argument("--version", metavar="VERSION", help="sync this version without editing VERSION")
    ap.add_argument("--print", dest="do_print", action="store_true", help="print version= / tag= lines")
    args = ap.parse_args()

    if args.set and args.version:
        fail("use either --set or --version, not both")

    if args.set:
        check_format(args.set)
        with open(VERSION_FILE, "w") as f:
            f.write(args.set + "\n")
        version = args.set
        print("VERSION -> %s" % version)
    elif args.version:
        version = args.version
    else:
        version = read_version()
    check_format(version)

    files = changed_files(version)
    if args.check:
        bad = [p for (p, old, new) in files if old != new]
        if bad:
            fail("out of sync with VERSION %s: %s (run python3 tools/sync_version.py)" % (
                version, ", ".join(os.path.basename(p) for p in bad)))
        print("sync_version: OK %s (project.godot, export_presets.cfg in sync with VERSION)" % version)
        write_outputs(version)
        return

    for (path, old, new) in files:
        if old != new:
            with open(path, "w") as f:
                f.write(new)
            print("updated %s -> %s" % (os.path.basename(path), version))
        else:
            print("up to date: %s (%s)" % (os.path.basename(path), version))
    write_outputs(version)
    if args.do_print:
        print("version=%s" % version)
        print("tag=v%s" % version)


if __name__ == "__main__":
    main()
