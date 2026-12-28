#!/usr/bin/env python3
"""Generate MANIFEST.sha256 and build a deterministic release zip for Software Factory 4.7.

Usage:
  build-release-zip.py [--repo DIR] [--out FILE] [--write-manifest] [--update-manifest]
"""
import hashlib
import os
import stat
import subprocess
import sys
import zipfile

if sys.version_info < (3, 14):
    sys.stderr.write("build-release-zip.py: Python 3.14 or newer is required.\n")
    sys.exit(1)

FIXED_DATE = (2026, 12, 18, 0, 0, 0)
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache"}
SKIP_FILES = {".DS_Store", "factory-setup.md", "template.md", "build.py"}
FORBIDDEN_LOCAL = {
    "models/models.json",
    "models/allowed-models.txt",
    "extra-permissions.json",
    "kit-path",
    "path.sh",
    "path.local",
    "install-state.json",
}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def is_executable(rel, repo=None):
    if rel in ("install", "hooks/dispatch", "tools/build-release-zip.py", "tools/gen_pi.py"):
        return True
    if rel.startswith("bin/") or rel.startswith("hooks/"):
        return True
    if repo is not None:
        full = os.path.join(repo, rel)
        try:
            with open(full, "rb") as f:
                if f.read(2) == b"#!":
                    return True
        except OSError:
            pass
    return False


def verify_on_disk_modes(repo, rels):
    """W-08: Assert every file on disk has mode 0o755 (executable/shebang) or 0o644."""
    for rel in rels:
        full = os.path.join(repo, rel)
        actual = stat.S_IMODE(os.lstat(full).st_mode)
        expected = 0o755 if is_executable(rel, repo) else 0o644
        ro_ok = (not os.access(repo, os.W_OK)) and (actual == (expected & ~0o222))
        if actual != expected and not ro_ok:
            raise RuntimeError(
                f"W-08: {rel} has mode {oct(actual)}, expected {oct(expected)}; "
                f"run chmod {expected:04o} {rel}."
            )


def run_hygiene_gate(repo):
    """Run deterministic bin/check-repo-hygiene.py before packaging the release zip."""
    gate = os.path.join(repo, "bin", "check-repo-hygiene.py")
    if not os.path.isfile(gate):
        return
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, gate, "--repo", repo], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip()
        raise RuntimeError(f"Repository hygiene gate failed:\n{detail}")


def collect_repo_files(repo):
    rels = []
    for dp, dns, fns in os.walk(repo):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
        for fn in sorted(fns):
            if fn in SKIP_FILES or fn.endswith(".pyc"):
                continue
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, repo).replace(os.sep, "/")
            if rel == "MANIFEST.sha256":
                continue
            if rel in FORBIDDEN_LOCAL or rel.startswith("rendered/") or rel.startswith("state/"):
                raise RuntimeError(f"Machine-local file found in repo tree: {rel}")
            rels.append(rel)
    return sorted(rels)


def manifest_text(repo, rels):
    lines = []
    for rel in rels:
        data = open(os.path.join(repo, rel), "rb").read()
        lines.append(f"{sha256_bytes(data)}  {rel}")
    content = "\n".join(lines) + "\n"
    return content


def write_manifest(repo, rels):
    content = manifest_text(repo, rels)
    mpath = os.path.join(repo, "MANIFEST.sha256")
    with open(mpath, "w", encoding="utf-8") as f:
        f.write(content)
    return mpath, content


def build_zip(repo, out_zip, version="4.7", write_manifest_file=False):
    rels = collect_repo_files(repo)
    verify_on_disk_modes(repo, rels)
    run_hygiene_gate(repo)
    manifest_txt = manifest_text(repo, rels)
    if write_manifest_file:
        write_manifest(repo, rels)
    top = f"software-factory-{version}"
    all_rels = sorted(rels + ["MANIFEST.sha256"])

    os.makedirs(os.path.dirname(os.path.abspath(out_zip)), exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in all_rels:
            if rel == "MANIFEST.sha256":
                data = manifest_txt.encode("utf-8")
                mode = 0o644
            else:
                full = os.path.join(repo, rel)
                data = open(full, "rb").read()
                mode = 0o755 if is_executable(rel, repo) else 0o644
            zi = zipfile.ZipInfo(f"{top}/{rel}", date_time=FIXED_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (0o100000 | mode) << 16
            zf.writestr(zi, data)

    with zipfile.ZipFile(out_zip, "r") as zf:
        names = set(zf.namelist())
        for n in names:
            if "/.git/" in n or "/__pycache__/" in n or n.endswith(".pyc") or n.endswith("/factory-setup.md"):
                raise RuntimeError(f"Forbidden entry inside zip: {n}")
        m_bytes = zf.read(f"{top}/MANIFEST.sha256").decode("utf-8")
        for line in m_bytes.splitlines():
            want, rel = line.split("  ", 1)
            entry = f"{top}/{rel}"
            if entry not in names:
                raise RuntimeError(f"Missing zip entry: {entry}")
            got = sha256_bytes(zf.read(entry))
            if got != want:
                raise RuntimeError(f"SHA-256 mismatch in zip for {rel}")

    zsha = sha256_bytes(open(out_zip, "rb").read())
    print(f"ZIP      {out_zip} ({len(all_rels)} files, SHA-256 {zsha})")
    return zsha


def main(argv):
    repo = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
    out_zip = None
    manifest_only = False
    write_mf = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--repo" and i + 1 < len(argv):
            i += 1
            repo = os.path.realpath(argv[i])
        elif a == "--out" and i + 1 < len(argv):
            i += 1
            out_zip = os.path.abspath(argv[i])
        elif a == "--update-manifest":
            manifest_only = True
        elif a == "--write-manifest":
            write_mf = True
        else:
            sys.stderr.write(f"build-release-zip.py: unknown option {a}\n")
            return 2
        i += 1

    ver = open(os.path.join(repo, "VERSION"), encoding="utf-8").read().strip()
    if manifest_only:
        rels = collect_repo_files(repo)
        verify_on_disk_modes(repo, rels)
        mpath, _ = write_manifest(repo, rels)
        print(f"MANIFEST {mpath} ({len(rels)} files)")
        return 0
    if not out_zip:
        out_zip = os.path.abspath(os.path.join(repo, "..", "out", f"software-factory-{ver}.zip"))
    build_zip(repo, out_zip, version=ver, write_manifest_file=write_mf)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
