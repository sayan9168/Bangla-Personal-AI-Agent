"""Per-user file area and the restricted shell that runs inside it."""
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from agent import db
from config import settings

MAX_FILE_BYTES = 200_000
MAX_WORKSPACE_BYTES = 20_000_000
MAX_OUTPUT_CHARS = 8_000


def root_of(user_id: str) -> Path:
    path = db.data_dir() / "workspace" / re.sub(r"[^\w-]", "_", user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def resolve(user_id: str, name: str) -> Path:
    """Map a user-supplied path into the workspace or refuse it."""
    root = root_of(user_id)
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("path is outside the workspace")
    return path


def list_files(user_id: str) -> str:
    root = root_of(user_id)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    lines = [f"{p.relative_to(root)} ({p.stat().st_size} bytes)" for p in files[:200]]
    return "\n".join(lines) or "The workspace is empty."


def read_file(user_id: str, path: str) -> str:
    target = resolve(user_id, path)
    if not target.is_file():
        raise ValueError(f"no such file: {path}")
    with target.open("rb") as f:
        text = f.read(MAX_FILE_BYTES).decode("utf-8", errors="replace")
    return _clip(text)


def write_file(user_id: str, path: str, content: str, append: bool = False) -> str:
    target = resolve(user_id, path)
    if target == root_of(user_id) or target.is_dir():
        raise ValueError("path is a directory")
    data = content.encode("utf-8")
    old_size = target.stat().st_size if target.is_file() else 0
    new_size = len(data) + (old_size if append else 0)
    if new_size > MAX_FILE_BYTES:
        raise ValueError(f"file would be larger than {MAX_FILE_BYTES} bytes")
    used = sum(p.stat().st_size for p in root_of(user_id).rglob("*") if p.is_file())
    if used - old_size + new_size > MAX_WORKSPACE_BYTES:
        raise ValueError("the workspace is full, delete some files first")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("ab" if append else "wb") as f:
        f.write(data)
    return f"Saved {path} ({new_size} bytes)."


def delete_file(user_id: str, path: str) -> str:
    target = resolve(user_id, path)
    if not target.is_file():
        raise ValueError(f"no such file: {path}")
    target.unlink()
    return f"Deleted {path}."


def run_shell(user_id: str, command: str) -> str:
    """Run one allowlisted program, without a shell, inside the workspace.

    Pipes, redirects and variables are not interpreted, paths may not leave the
    workspace, and the process does not inherit our environment (API keys).
    """
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        raise ValueError(f"cannot parse command: {exc}") from None
    if not argv:
        raise ValueError("empty command")

    allowed = {c.strip() for c in settings.shell_allowed_commands.split(",") if c.strip()}
    if argv[0] not in allowed:
        raise ValueError(f"{argv[0]!r} is not allowed. Allowed: {', '.join(sorted(allowed))}")
    for arg in argv[1:]:
        _check_argument(user_id, arg)
    program = shutil.which(argv[0])
    if not program:
        raise ValueError(f"{argv[0]!r} is not installed")

    root = root_of(user_id)
    try:
        result = subprocess.run(
            [program, *argv[1:]],
            cwd=root,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(root)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=settings.shell_timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        return f"Stopped after {settings.shell_timeout_seconds} seconds."
    output = _clip(result.stdout.decode("utf-8", errors="replace").strip())
    return f"exit code {result.returncode}\n{output}"


def _check_argument(user_id: str, arg: str) -> None:
    # Options can hide a path ("-f/etc/passwd", "--file=/etc/passwd").
    if arg.startswith("-") and "/" in arg:
        raise ValueError(f"paths inside options are not allowed: {arg}")
    if arg.startswith("~") or ".." in Path(arg).parts or ".." in arg.split("="):
        raise ValueError(f"path is outside the workspace: {arg}")
    resolve(user_id, arg)


def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + f"\n… (cut, {len(text)} characters in total)"
