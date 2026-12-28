#!/usr/bin/env python3
"""~/factory-kit/bin/factory_lock.py: file locks and safe file writes for the factory tools (version 4.5).

Dec 16, 2026 (t264u, parallel requests): several OpenCode instances can run factory requests at the same time, so
every shared file is written under a lock. Python 3.14 or newer, standard library only. It installs nothing.

The lock is fcntl.flock on a lock file. The operating system releases it when the process that holds it stops (also
after a kill or a crash). So a stale lock is one whose holder process is gone, and the next caller gets it at once. A
lock is never taken away by its age: a slow holder that is still running keeps its lock. The lock file stays (it is
never deleted, because a deleted lock file lets two processes hold "the same" lock). Its text names the holder (PID,
host, time, what) for the messages. flock needs a local disk (APFS or ext4), not a network folder.

Library (the Python helpers import it):
  FileLock(path, timeout=30, what="")   a context manager; LockTimeout when the lock is busy for longer than timeout
  atomic_write(path, text)              a temporary file in the same folder, write, flush, fsync, os.replace, and
                                        fsync of the folder
  create_new(path, text)                like atomic_write, but it fails with FileExistsError when path exists (O_EXCL)

Command line (the shell helpers use it; macOS has no flock command):
  factory_lock.py run LOCKFILE [--timeout S] [--what TEXT] -- COMMAND [ARGS...]
        Run COMMAND while this process holds the lock. Exit: the exit code of COMMAND, or 75 when the lock stayed busy
        for S seconds (default 600). SIGINT and SIGTERM go to COMMAND.
  factory_lock.py holder LOCKFILE       print the holder text of a lock that is held now, or "free"
  factory_lock.py git-user [--cwd DIR] [--optional]
        Print the Git user name (git config user.name, fallback git config user.email) for recorded names.
"""
import os as _os, sys as _sys
_kb = _os.path.dirname(_os.path.realpath(__file__))
if _kb not in _sys.path:
    _sys.path.insert(0, _kb)
try:
    import factory_env as _fenv
    _fenv.apply_path(__file__)
except Exception:
    pass
if _sys.version_info < (3, 14):  # version 4.5 (Dec 15, 2026): the factory needs Python 3.14 or newer
    import os as _os, shutil as _shutil, subprocess as _sp
    for _n in ("python3", "python3.14", "python3.15", "python3.16"):
        _p = _shutil.which(_n)
        if _p and _sp.run([_p, "-c", "import sys; sys.exit(sys.version_info < (3, 14))"], stdin=_sp.DEVNULL, stdout=_sp.DEVNULL,
                          stderr=_sp.DEVNULL).returncode == 0:
            _os.execv(_p, [_p] + _sys.argv)
    _sys.stderr.write("factory_lock.py: Python 3.14 or newer is necessary; this is Python %d.%d. Install it yourself: "
                      "brew install python@3.14 (or: uv python install 3.14).\n" % _sys.version_info[:2])
    _sys.exit(2)

import errno
import fcntl
import os
import re
import signal
import socket
import subprocess
import sys
import secrets
import stat
import time
import factory_git  # noqa: E402


class LockTimeout(Exception):
    def __init__(self, path, holder):
        super().__init__("%s is locked by %s" % (path, holder or "another process"))
        self.path, self.holder = path, holder


def holder_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def _try(fd):
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as e:
        if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES):
            return False
        raise


class FileLock:
    """An exclusive flock on PATH. Re-entrant use in one process is not supported (one FileLock object, one holder)."""

    def __init__(self, path, timeout=30.0, what="", poll=0.05, on_wait=None):
        self.path, self.timeout, self.what, self.poll, self.on_wait = path, timeout, what, poll, on_wait
        self.fd = None

    def acquire(self):
        d = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(d, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0), 0o600)
        end = time.monotonic() + max(0.0, float(self.timeout))
        told = False
        try:
            while not _try(fd):
                if not told and self.on_wait:
                    self.on_wait(holder_text(self.path))
                    told = True
                if time.monotonic() >= end:
                    raise LockTimeout(self.path, holder_text(self.path))
                time.sleep(self.poll)
        except BaseException:
            os.close(fd)
            raise
        self.fd = fd
        info = "pid=%d host=%s time=%s what=%s\n" % (os.getpid(), socket.gethostname(), time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                                                    (self.what or "-").replace("\n", " ")[:200])
        try:
            os.ftruncate(fd, 0)
            os.pwrite(fd, info.encode(), 0)
        except OSError:
            pass
        return self

    def release(self):
        if self.fd is not None:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_UN)
            finally:
                os.close(self.fd)
                self.fd = None

    __enter__ = acquire

    def __exit__(self, *a):
        self.release()


def is_held(path):
    """True when another process holds the lock now (a short probe; it never waits)."""
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return False
    try:
        if _try(fd):
            fcntl.flock(fd, fcntl.LOCK_UN)
            return False
        return True
    finally:
        os.close(fd)


def _fsync_dir(d):
    try:
        fd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _is_within(base, path):
    try:
        return os.path.commonpath([base, path]) == base
    except ValueError:
        return False


def write_root(path):
    """Return the root that contains the .factory component of PATH, or None for a standalone path."""
    abs_path = os.path.abspath(os.fspath(path))
    parts = abs_path.split(os.sep)
    for i, part in enumerate(parts):
        if part == ".factory":
            return os.sep.join(parts[:i]) or os.sep
    return None


def _lstat_no_link(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(st.st_mode):
        raise PermissionError(f"refusing symlink path: {path}")
    return st


def _target_under_root(abs_path, root):
    abs_root = os.path.abspath(os.fspath(root))
    real_root = os.path.realpath(abs_root)
    if _is_within(abs_root, abs_path):
        rel = os.path.relpath(abs_path, abs_root)
    elif _is_within(real_root, abs_path):
        rel = os.path.relpath(abs_path, real_root)
    else:
        # The path can use an alias of a directory above the root while root is already resolved.
        # Match the shortest prefix that identifies the root, and keep all remaining components unresolved.
        rel = None
        parts = abs_path.split(os.sep)
        for i in range(2, len(parts) + 1):
            prefix = os.sep.join(parts[:i])
            if os.path.realpath(prefix) == real_root:
                rel = os.sep.join(parts[i:]) or "."
                break
        if rel is None:
            raise PermissionError(f"path escapes root: {abs_path}")
    if rel == ".":
        _lstat_no_link(abs_path)
        raise PermissionError(f"refusing to write the root itself: {abs_path}")
    return real_root, rel


def _check_no_symlink_ancestors(path, root=None):
    """Validate the target and every ancestor below root. Symlinks above root are allowed."""
    abs_path = os.path.abspath(os.fspath(path))
    if root is None:
        root = write_root(abs_path)
    if root is not None:
        real_root, rel = _target_under_root(abs_path, root)
        cur = real_root
        for part in rel.split(os.sep):
            if not part or part == ".":
                continue
            cur = os.path.join(cur, part)
            _lstat_no_link(cur)
        _lstat_no_link(cur)
        parent = os.path.dirname(cur)
        real_parent = os.path.realpath(parent)
        if not _is_within(real_root, real_parent):
            raise PermissionError(f"resolved parent escapes root: {parent}")
        return cur, parent
    _lstat_no_link(abs_path)
    return abs_path, os.path.dirname(abs_path)


def _ensure_safe_parent(target, root=None):
    if root is None:
        root = write_root(target)
    if root is not None:
        real_root, rel = _target_under_root(os.path.abspath(os.fspath(target)), root)
        cur = real_root
        for part in rel.split(os.sep)[:-1]:
            if not part or part == ".":
                continue
            cur = os.path.join(cur, part)
            st = _lstat_no_link(cur)
            if st is None:
                try:
                    os.mkdir(cur)
                except FileExistsError:
                    pass
                st = _lstat_no_link(cur)
            if st is None or not stat.S_ISDIR(st.st_mode):
                raise NotADirectoryError(cur)
    else:
        os.makedirs(os.path.dirname(target), exist_ok=True)


def _tmp(path, text, mode, root=None):
    abs_path, d = _check_no_symlink_ancestors(path, root=root)
    _ensure_safe_parent(abs_path, root=root)
    base = os.path.basename(abs_path)
    create_mode = 0o600 if mode is None else (mode & 0o7777)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = None
    tmp = None
    for _ in range(32):
        cand = os.path.join(d, f".{base}.{secrets.token_hex(8)}.tmp")
        try:
            fd = os.open(cand, flags, create_mode)
            tmp = cand
            break
        except FileExistsError:
            continue
    if fd is None or tmp is None:
        raise FileExistsError(f"could not allocate unique temp file in {d}")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8") if isinstance(text, str) else text)
            f.flush()
            os.fsync(f.fileno())
        if mode is None:
            try:
                st = os.lstat(abs_path)
                if stat.S_ISLNK(st.st_mode):
                    raise PermissionError(f"refusing symlink target: {abs_path}")
                mode = st.st_mode & 0o7777
            except FileNotFoundError:
                mode = 0o644
        os.chmod(tmp, mode)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return d, tmp


def safe_atomic_write(path, content, mode=0o644, root=None):
    """Symlink-safe atomic write with ancestor lstat validation, O_EXCL|O_NOFOLLOW, and fsync."""
    abs_path, _ = _check_no_symlink_ancestors(path, root=root)
    d, tmp = _tmp(abs_path, content, mode, root=root)
    try:
        _check_no_symlink_ancestors(abs_path, root=root)
        os.replace(tmp, abs_path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    _fsync_dir(d)


def safe_open_write(path, mode="w", *, file_mode=0o644, root=None, encoding="utf-8", errors=None, newline=None):
    """Symlink-safe file open for writing or appending using O_NOFOLLOW and ancestor checks."""
    abs_path, parent = _check_no_symlink_ancestors(path, root=root)
    _ensure_safe_parent(abs_path, root=root)
    _check_no_symlink_ancestors(abs_path, root=root)
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    if "a" in mode:
        flags |= os.O_APPEND
    elif "x" in mode:
        flags |= os.O_EXCL
    else:
        flags |= os.O_TRUNC
    fd = os.open(abs_path, flags, file_mode)
    if "b" in mode:
        return os.fdopen(fd, mode)
    return os.fdopen(fd, mode, encoding=encoding, errors=errors, newline=newline)


def atomic_write(path, text, mode=None, root=None):
    """Replace PATH with TEXT in one step: a reader sees the old file or the new file, never a part."""
    safe_atomic_write(path, text, mode=mode, root=root)


def create_new(path, text, mode=None, root=None):
    """Create PATH with TEXT; FileExistsError when PATH exists. Never replaces a file of another writer."""
    d, tmp = _tmp(path, text, mode, root=root)
    try:
        abs_path, _ = _check_no_symlink_ancestors(path, root=root)
        os.link(tmp, abs_path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    _fsync_dir(d)


def _cmd_run(argv):
    timeout, what = 600.0, ""
    i = 1
    while i < len(argv) and argv[i] != "--":
        if argv[i] == "--timeout" and i + 1 < len(argv):
            timeout = float(argv[i + 1]); i += 2
        elif argv[i] == "--what" and i + 1 < len(argv):
            what = argv[i + 1]; i += 2
        else:
            return _usage()
    cmd = argv[i + 1:]
    if not argv or i >= len(argv) or not cmd:
        return _usage()
    path = argv[0]

    def waiting(h):
        sys.stderr.write("factory-lock: waiting for %s (held by: %s)\n" % (what or path, h or "another process"))
        sys.stderr.flush()
    try:
        lk = FileLock(path, timeout=timeout, what=what or " ".join(cmd)[:200], poll=0.1, on_wait=waiting).acquire()
    except LockTimeout as e:
        sys.stderr.write("factory-lock: STOP. %s stayed locked for %d seconds (held by: %s). Nothing ran. If no factory "
                         "command runs now, the holder is gone and the next try gets the lock.\n" % (what or path, timeout,
                                                                                                    e.holder or "unknown"))
        return 75
    try:
        p = subprocess.Popen(cmd)
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, lambda n, f, p=p: p.send_signal(n))
        while True:
            try:
                rc = p.wait()
                break
            except InterruptedError:
                continue
        return rc if rc >= 0 else 128 - rc
    finally:
        lk.release()


def _git_cfg(key, cwd=None):
    args = (["-C", cwd] if cwd else []) + ["config", "--get", key]
    try:
        p = factory_git.run_git(args, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return ""
    if p.returncode != 0:
        return ""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", p.stdout).strip()[:120]


def git_user_name(cwd=None, required=True):
    """Return the Git user name (git config user.name, fallback git config user.email) for recorded names."""
    name = _git_cfg("user.name", cwd=cwd) or _git_cfg("user.email", cwd=cwd)
    if name:
        return name
    if required:
        raise RuntimeError(
            'git config user.name is not set (and git config user.email is not set). '
            'Set your name first: git config user.name "Your Name"'
        )
    return ""


def _cmd_git_user(argv):
    cwd, required = None, True
    i = 0
    while i < len(argv):
        if argv[i] == "--cwd" and i + 1 < len(argv):
            cwd = argv[i + 1]; i += 2
        elif argv[i] == "--optional":
            required = False; i += 1
        else:
            return _usage()
    try:
        name = git_user_name(cwd=cwd, required=required)
    except RuntimeError as e:
        sys.stderr.write("factory-lock: %s\n" % e)
        return 1
    if name:
        print(name)
    return 0


def _usage():
    sys.stderr.write("usage: factory_lock.py run LOCKFILE [--timeout S] [--what TEXT] -- COMMAND [ARGS...] | "
                     "factory_lock.py holder LOCKFILE | factory_lock.py git-user [--cwd DIR] [--optional]\n")
    return 2


def main(argv):
    if len(argv) >= 2 and argv[0] == "run":
        return _cmd_run(argv[1:])
    if len(argv) == 2 and argv[0] == "holder":
        if is_held(argv[1]):
            print(holder_text(argv[1]) or "held")
        else:
            print("free")
        return 0
    if len(argv) >= 1 and argv[0] == "git-user":
        return _cmd_git_user(argv[1:])
    return _usage()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
