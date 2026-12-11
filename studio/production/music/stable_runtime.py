"""Життєвий цикл офлайн-воркера Medium, GPU і журнал ресурсів."""

from contextlib import ExitStack
from ctypes import byref, sizeof, windll
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread

from studio.comfy_client import ComfyClient, ComfyError
from tools.resource_monitor import MIB, ResourceMonitor, _MemoryStatus
from ..runtime import ROOT, file_lock, read_json, write_json
from .engines import ACE, DEFAULT_ENGINE, STABLE, STABLE_PROFILE


WORKER = STABLE_PROFILE.with_name("worker.py")
RUNTIME_ROOT = Path(r"D:\AI\stable-audio-3")


def runtime_paths():
    root = Path(os.getenv("STUDIO_STABLE_AUDIO_RUNTIME") or RUNTIME_ROOT).resolve()
    storage = Path((ROOT / "studio/storage-root.txt").read_text(encoding="utf-8-sig").strip())
    return root, storage / "cache/stable-audio-3"


def python_path(root):
    return root / ".venv/Scripts/python.exe"


def preflight(profile, cache):
    try:
        queue = ComfyClient(request_timeout=3).queue()
    except ComfyError:
        queue = {}
    if any(queue.values()):
        raise RuntimeError("ComfyUI має активні або очікувані завдання. Повторіть після черги.")
    free = subprocess.check_output(
        ["nvidia-smi", "--id=0", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
        text=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if int(free.strip()) < profile["min_free_vram_mib"]:
        raise RuntimeError(f"Для Medium потрібні {profile['min_free_vram_mib']} МіБ вільної VRAM. "
                           f"Зараз доступно {free.strip()} МіБ.")
    memory = _MemoryStatus()
    memory.length = sizeof(memory)
    needed = profile["min_free_ram_mib"]
    if not windll.kernel32.GlobalMemoryStatusEx(byref(memory)) or memory.physical_free < needed * MIB:
        raise RuntimeError(f"Для холодного завантаження Medium потрібно {needed} МіБ вільної RAM.")
    if not (cache / "hub").is_dir():
        raise FileNotFoundError(f"Офлайн-кеш Stable Audio Medium відсутній: {cache / 'hub'}")


def engine_status():
    root, cache = runtime_paths()
    profile = read_json(STABLE_PROFILE)
    repo = cache / "hub/models--stabilityai--stable-audio-3-medium"
    ref = repo / "refs/main"
    manifest = read_json(STABLE_PROFILE.with_name("snapshot.json"))
    snapshot = repo / "snapshots" / profile["revision"]
    installed = python_path(root).is_file() and ref.is_file() and ref.read_text(encoding="ascii").strip() == profile["revision"]
    installed = installed and all((snapshot / row["file"]).is_file() for row in manifest["artifacts"])
    return {ACE: {"default": DEFAULT_ENGINE == ACE, "source": "ComfyUI"},
            STABLE: {**profile, "default": DEFAULT_ENGINE == STABLE, "installed_files_present": installed,
                     "runtime_path": str(root), "offline_cache": str(cache / "hub")}}


class StableWorker:
    def __init__(self):
        self.scope = ExitStack()
        self.profile = read_json(STABLE_PROFILE)
        self.process = None
        self.worker_pid = None
        self.responses = Queue()
        self.reserved = False
        self.log = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            if self.process:
                if self.process.poll() is None:
                    try:
                        self.process.stdin.close()
                        self.process.wait(timeout=8)
                    except (BrokenPipeError, subprocess.TimeoutExpired):
                        self.abort()
                self.process.stdout.close()
        finally:
            self.scope.close()

    def abort(self):
        if self.process and self.process.poll() is None:
            subprocess.run(
                ["taskkill", "/PID", str(self.process.pid), "/T", "/F"], timeout=10,
                capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            self.process.wait(timeout=10)

    def receive(self):
        try:
            response = self.responses.get(timeout=self.profile["timeout_seconds"])
        except Empty as error:
            self.abort()
            raise TimeoutError("Вичерпано тайм-аут локального воркера Medium.") from error
        if response is None:
            raise RuntimeError("Воркер Medium завершився до відповіді. Перевірте stderr у журналі спроби.")
        return json.loads(response)

    def reserve(self):
        if not self.reserved:
            root, _ = runtime_paths()
            if not python_path(root).is_file():
                raise FileNotFoundError(f"Немає офлайн-профілю Medium: {python_path(root)}")
            self.scope.enter_context(file_lock(root / ".gpu.lock", self.profile["timeout_seconds"]))
            self.reserved = True

    def start(self, log):
        root, cache = runtime_paths()
        preflight(self.profile, cache)
        self.log = log
        stream = self.scope.enter_context(log.open("ab"))
        env = {**os.environ, "PYTHONNOUSERSITE": "1", "HF_HOME": str(cache / "hf-home"),
               "HF_HUB_CACHE": str(cache / "hub"), "HF_XET_CACHE": str(cache / "xet"),
               "TEMP": str(cache / "temp"), "TMP": str(cache / "temp")}
        env.pop("HF_TOKEN", None)
        self.process = subprocess.Popen(
            [str(python_path(root)), "-X", "utf8", "-B", "-u", str(WORKER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stream, encoding="utf-8",
            env=env, creationflags=subprocess.CREATE_NO_WINDOW,
        )

        def read():
            for line in self.process.stdout:
                self.responses.put(line)
            self.responses.put(None)

        Thread(target=read, daemon=True).start()
        self.worker_pid = self.receive()["pid"]

    def execute(self, request, folder, attempt):
        if self.process is None:
            self.start(attempt / "worker.stderr.log")
        monitor = ResourceMonitor(self.worker_pid)
        try:
            with monitor:
                self.process.stdin.write(json.dumps({"parameters": request, "folder": str(folder)}) + "\n")
                self.process.stdin.flush()
                result = self.receive()
        except KeyboardInterrupt:
            self.abort()
            raise
        finally:
            write_json(attempt / "resources.json", {
                "pid": self.worker_pid, "samples": monitor.samples, "peaks": monitor.peaks(),
                "errors": sorted(monitor.errors),
            })
        if not result["ok"]:
            raise RuntimeError(f"Medium · {result['type']} · {result['error']}")
        return result
