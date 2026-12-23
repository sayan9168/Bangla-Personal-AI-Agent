"""Per-user file area and the restricted shell that runs inside it."""
import re
import shlex
import shutil
import subprocess
import threading
from pathlib import Path
from typing import List

from agent import db, documents
from config import settings

MAX_FILE_BYTES = 200_000
MAX_WORKSPACE_BYTES = 100_000_000
MAX_OUTPUT_CHARS = 8_000


def root_of(user_id: str) -> Path:
    path = db.data_dir() / "workspace" / re.sub(r"[^\w-]", "_", user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def resolve(user_id: str, name: str) -> Path:
    """Map a user-supplied path into the workspace or refuse it."""
    if any(ord(c) < 32 for c in name):
        raise ValueError("control characters are not allowed in paths")
    if any(len(part.encode()) > 200 for part in Path(name).parts) or len(name) > 500:
        raise ValueError("path is too long")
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


def read_file(user_id: str, path: str, start: int = 0) -> str:
    """Text of a file (also PDF and DOCX), from character `start`."""
    target = resolve(user_id, path)
    if not target.is_file():
        raise ValueError(f"no such file: {path}")
    text = documents.extract_text(target.name, target.read_bytes())
    start = max(0, start)
    part = text[start : start + MAX_OUTPUT_CHARS]
    end = start + len(part)
    if end < len(text):
        part += f"\n… ({len(text)} characters in total, continue with start={end})"
    return part


def save_upload(user_id: str, filename: str, data: bytes) -> str:
    """Store a file the user sent. Returns its path in the workspace."""
    name = Path(re.sub(r"[^\w\u0980-\u09ff.-]+", "_", filename).strip("._-") or "file")
    stem, suffix = name.stem[:50], name.suffix[:10]
    _check_quota(user_id, len(data))
    folder = root_of(user_id) / "inbox"
    folder.mkdir(exist_ok=True)
    for i in range(1, 1000):
        target = folder / (f"{stem}{suffix}" if i == 1 else f"{stem}-{i}{suffix}")
        try:
            with target.open("xb") as f:
                f.write(data)
            return f"inbox/{target.name}"
        except FileExistsError:
            continue
    raise ValueError("too many files with this name")


def move_all(source: str, target: str) -> None:
    """Move a user's files into a folder of another user's workspace."""
    old = root_of(source)
    if any(old.iterdir()):
        shutil.move(str(old), str(_free_folder(root_of(target) / f"from_{old.name}")))


def _free_folder(path: Path) -> Path:
    candidate, i = path, 2
    while candidate.exists():
        candidate, i = path.with_name(f"{path.name}-{i}"), i + 1
    return candidate


def _check_quota(user_id: str, extra: int) -> None:
    used = sum(p.stat().st_size for p in root_of(user_id).rglob("*") if p.is_file())
    if used + extra > MAX_WORKSPACE_BYTES:
        raise ValueError("the workspace is full, delete some files first")


def write_file(user_id: str, path: str, content: str, append: bool = False) -> str:
    target = resolve(user_id, path)
    if target == root_of(user_id) or target.is_dir():
        raise ValueError("path is a directory")
    data = content.encode("utf-8")
    old_size = target.stat().st_size if target.is_file() else 0
    new_size = len(data) + (old_size if append else 0)
    if new_size > MAX_FILE_BYTES:
        raise ValueError(f"file would be larger than {MAX_FILE_BYTES} bytes")
    _check_quota(user_id, new_size - old_size)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("ab" if append else "wb") as f:
            f.write(data)
    except OSError as exc:
        raise ValueError(f"cannot write {path[:100]}: {exc.strerror}") from None
    return f"Saved {path} ({new_size} bytes)."


def delete_file(user_id: str, path: str) -> str:
    target = resolve(user_id, path)
    if not target.is_file():
        raise ValueError(f"no such file: {path}")
    target.unlink()
    return f"Deleted {path}."


def _check_options(program: str, args: List[str]) -> None:
    """Options of harmless programs that write, or read paths we cannot check."""
    if program == "uniq" and sum(not a.startswith("-") and not a.isdigit() for a in args) > 1:
        raise ValueError("uniq takes one file here, the second one would be overwritten")
    if program == "date" and any(re.match(r"-[uR]*s|--s", a) for a in args):
        raise ValueError("setting the clock is not allowed")
    if program in ("wc", "du") and any(a.startswith("--f") for a in args):
        raise ValueError("--files0-from is not allowed")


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
    _check_options(argv[0], argv[1:])
    program = shutil.which(argv[0])
    if not program:
        raise ValueError(f"{argv[0]!r} is not installed")

    root = root_of(user_id)
    with subprocess.Popen(
        [program, *argv[1:]],
        cwd=root,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(root)},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as process:
        timed_out = threading.Event()

        def stop() -> None:
            timed_out.set()
            process.kill()

        timer = threading.Timer(settings.shell_timeout_seconds, stop)
        timer.start()
        try:
            # Read a bounded amount: the output could be far larger than memory.
            data = process.stdout.read(MAX_OUTPUT_CHARS * 4 + 1)
            too_long = len(data) > MAX_OUTPUT_CHARS * 4
            if too_long:
                process.kill()
            code = process.wait()
        finally:
            timer.cancel()
    output = data.decode("utf-8", errors="replace").strip()
    if too_long:
        return f"{output[:MAX_OUTPUT_CHARS]}\n… (stopped, the output is too long)"
    output = _clip(output)
    if timed_out.is_set():
        return f"Stopped after {settings.shell_timeout_seconds} seconds.\n{output}".strip()
    return f"exit code {code}\n{output}"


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
