"""Code guard for the runtime copy (/root/rpg).

Game code is developed elsewhere and only arrives via `git pull`. While the
game runs, models in the Kai chat must not change it — but in the sandbox
everybody is root, so file permissions cannot enforce that. Instead this
guard repairs the damage:

  * local edits / new files in the repo  -> archived to rpg_save/guard/<time>/, then reset
  * local commits not on the remote      -> archived as patches, then reset to the remote
  * git hooks block commit/push from the runtime copy (override: RPG_DEV=1)

It runs from start_webui.sh, from hud.py on every turn and every 60 s inside
the WebUI server (whose code is already loaded, so even an edited guard.py
on disk cannot switch it off).

    python3 /root/rpg/guard.py            # check + repair, print what happened
    python3 /root/rpg/guard.py --status   # only report
"""
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpgpaths  # noqa: E402

REPO = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.environ.get("RPG_RUNTIME_DIR", "/root/rpg")
GUARD_DIR = os.path.join(rpgpaths.SAVE_DIR, "guard")

HOOK = """#!/bin/sh
# Installed by guard.py: the runtime copy never commits or pushes.
[ "$RPG_DEV" = "1" ] && exit 0
echo "BLOCKIERT: /root/rpg ist die Laufzeit-Kopie des Spiels. Code wird nur in der" >&2
echo "Dev environment changed and fetched via 'git pull'. (Override: RPG_DEV=1)" >&2
exit 1
"""


def is_runtime():
    try:
        return os.path.realpath(REPO) == os.path.realpath(RUNTIME_DIR)
    except OSError:
        return False


def git(*args, check=False):
    res = subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=30)
    if check and res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
    return res


def install_hooks():
    hooks = os.path.join(REPO, ".git", "hooks")
    if not os.path.isdir(hooks):
        return
    for name in ("pre-commit", "pre-push", "pre-merge-commit", "pre-rebase"):
        path = os.path.join(hooks, name)
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == HOOK:
                    continue
        except OSError:
            pass
        with open(path, "w", encoding="utf-8") as f:
            f.write(HOOK)
        os.chmod(path, 0o755)


def _archive_dir():
    d = os.path.join(GUARD_DIR, time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(d, exist_ok=True)
    return d


def _log(msg):
    os.makedirs(GUARD_DIR, exist_ok=True)
    with open(os.path.join(GUARD_DIR, "guard.log"), "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")


def check(repair=True):
    """Return a list of human-readable findings (empty = clean)."""
    if not is_runtime() or not os.path.isdir(os.path.join(REPO, ".git")):
        return []
    if os.path.exists(os.path.join(REPO, ".git", "index.lock")):
        return []  # a git operation (e.g. git pull) is running right now
    install_hooks()
    findings = []

    # 1) commits that exist only locally (a model committed something)
    ahead = git("rev-list", "--count", "@{u}..HEAD")
    if ahead.returncode == 0 and ahead.stdout.strip() not in ("", "0"):
        findings.append(f"{ahead.stdout.strip()} lokale(r) Commit(s), die nicht auf GitHub sind")
        if repair:
            d = _archive_dir()
            git("format-patch", "-q", "-o", d, "@{u}..HEAD")
            git("reset", "-q", "--hard", "@{u}", check=True)
            _log(f"reset local commits to upstream, patches in {d}")

    # 2) modified / deleted / new files
    status = git("status", "--porcelain", "--untracked-files=all", "-z")  # -z: names unquoted (umlauts, spaces)
    lines = [ln for ln in status.stdout.split("\0") if ln.strip()]
    if lines:
        findings.append(f"{len(lines)} changed/new file(s): " + ", ".join(ln[3:] for ln in lines[:5])
                        + (" …" if len(lines) > 5 else ""))
        if repair:
            d = _archive_dir()
            with open(os.path.join(d, "status.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            with open(os.path.join(d, "changes.diff"), "w", encoding="utf-8") as f:
                f.write(git("diff", "HEAD").stdout)
            for ln in lines:
                if ln.startswith("??"):
                    rel = ln[3:]
                    src = os.path.join(REPO, rel)
                    if os.path.isfile(src):
                        dst = os.path.join(d, "untracked", rel)
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copy2(src, dst)
            git("reset", "-q", "--hard", "HEAD", check=True)
            git("clean", "-fdq", check=True)
            _log(f"restored {len(lines)} file(s), evidence in {d}")
    return findings


def main(argv):
    if not is_runtime():
        print(f"Guard inactive: {REPO} is not the runtime copy ({RUNTIME_DIR}).")
        return 0
    findings = check(repair="--status" not in argv)
    if not findings:
        print("Guard: game code unchanged.")
        return 0
    verb = "found" if "--status" in argv else f"repaired (record in {GUARD_DIR})"
    for f in findings:
        print(f"Guard: {f} – {verb}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
