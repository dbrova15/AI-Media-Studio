"""Вибірка зайнятої VRAM та RAM на Windows."""

import ctypes
import subprocess
import threading
import time
from ctypes import wintypes

MIB = 1024**2
SAMPLE_INTERVAL = 0.75
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.DWORD),
        ("load", wintypes.DWORD),
        ("physical_total", ctypes.c_ulonglong),
        ("physical_free", ctypes.c_ulonglong),
        ("page_total", ctypes.c_ulonglong),
        ("page_free", ctypes.c_ulonglong),
        ("virtual_total", ctypes.c_ulonglong),
        ("virtual_free", ctypes.c_ulonglong),
        ("extended_virtual_free", ctypes.c_ulonglong),
    ]


class _ProcessCounters(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.DWORD),
        ("faults", wintypes.DWORD),
        ("peak_working_set", ctypes.c_size_t),
        ("working_set", ctypes.c_size_t),
        ("quota_peak_paged_pool", ctypes.c_size_t),
        ("quota_paged_pool", ctypes.c_size_t),
        ("quota_peak_non_paged_pool", ctypes.c_size_t),
        ("quota_non_paged_pool", ctypes.c_size_t),
        ("pagefile", ctypes.c_size_t),
        ("peak_pagefile", ctypes.c_size_t),
    ]


class ResourceMonitor:
    def __init__(self, pid: int, *, gpu: bool = True):
        self.pid = pid
        self.gpu = gpu
        self.samples = []
        self.errors = set()
        self.stop = threading.Event()
        self.started = None
        self.thread = threading.Thread(target=self._sample_loop, daemon=True)
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.process = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, False, pid)
        self.process_memory = ctypes.windll.psapi.GetProcessMemoryInfo
        self.process_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessCounters), wintypes.DWORD]

    def __enter__(self):
        self.started = time.monotonic()
        self._sample()
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()
        self._sample()
        if self.process:
            ctypes.windll.kernel32.CloseHandle(self.process)

    def _sample_loop(self):
        while not self.stop.wait(SAMPLE_INTERVAL):
            self._sample()

    def _sample(self):
        sample = {"seconds": round(time.monotonic() - self.started, 3)}
        status = _MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            sample["system_ram_mib"] = round((status.physical_total - status.physical_free) / MIB, 1)
        else:
            self.errors.add("Не вдалося прочитати загальну RAM.")
        counters = _ProcessCounters()
        counters.length = ctypes.sizeof(counters)
        if self.process and self.process_memory(self.process, ctypes.byref(counters), counters.length):
            sample["comfy_ram_mib"] = round(counters.working_set / MIB, 1)
        else:
            self.errors.add(f"Не вдалося прочитати RAM процесу {self.pid}.")
        if self.gpu:
            self._sample_gpu(sample)
        self.samples.append(sample)

    def _sample_gpu(self, sample):
        try:
            output = subprocess.check_output(
                ["nvidia-smi", "--id=0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                text=True, timeout=3, creationflags=subprocess.CREATE_NO_WINDOW,
                stderr=subprocess.DEVNULL,
            )
            sample["gpu_vram_mib"] = int(output.strip())
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.errors.add(f"Не вдалося прочитати NVIDIA VRAM ({type(exc).__name__}).")

    def peaks(self):
        return {
            key: max((row[key] for row in self.samples if key in row), default=None)
            for key in ("gpu_vram_mib", "comfy_ram_mib", "system_ram_mib")
        }
