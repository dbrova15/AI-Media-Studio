"""Спільні шляхи та виклик локальних інструментів."""

from contextlib import contextmanager
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import time


ROOT = Path(__file__).resolve().parents[2]
PRODUCTION = ROOT / "production"
KRITA = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Krita (x64)" / "bin"


def tool(name):
    found = os.environ.get(f"STUDIO_{name.upper()}") or shutil.which(name)
    if found:
        return found
    bundled = KRITA / f"{name}.exe"
    if bundled.is_file():
        return str(bundled)
    raise FileNotFoundError(f"{name}: задайте STUDIO_{name.upper()} або додайте до PATH")


def run(args, *, capture=False, capture_stderr=False, stdin=None, cwd=None):
    output = subprocess.run(
        [str(arg) for arg in args], input=stdin, capture_output=capture or capture_stderr,
        cwd=cwd, encoding="utf-8", errors="replace",
        env={**os.environ, "REMOTION_DISABLE_TELEMETRY": "1", "PYTHONUTF8": "1"},
    )
    if output.returncode:
        detail = output.stderr.strip() if output.stderr else ""
        raise RuntimeError(f"{Path(args[0]).name}: код {output.returncode}\n{detail}")
    return output.stderr if capture_stderr else output.stdout


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def key(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def file_lock(path, timeout):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if lock.tell() == 0:
            lock.write(b"\0")
            lock.flush()
        deadline = time.monotonic() + timeout
        while True:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Ресурс зайнято: {path.name}") from None
                time.sleep(.25)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def probe(path):
    return json.loads(run([tool("ffprobe"), "-v", "error", "-show_format", "-show_streams",
                           "-of", "json", path], capture=True))
