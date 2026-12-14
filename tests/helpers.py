import subprocess
import sys


def run(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    )


def commit(root, message="c"):
    run(root, "add", "-A")
    run(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", message)


def py(code):
    """argv (as TOML) for a check that runs a Python one-liner."""
    quoted = code.replace("\\", "\\\\").replace('"', '\\"')
    return f'["{sys.executable}", "-c", "{quoted}"]'


def publish(root, message="c"):
    """Commit and move origin/main there, as if the commit had been merged upstream."""
    commit(root, message)
    run(root, "update-ref", "refs/remotes/origin/main", "HEAD")
