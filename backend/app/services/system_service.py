"""Informações do sistema (CPU, memória, disco, bateria e processos)."""

import os
import platform
import socket
import threading
import time
from typing import Any

import psutil

TOP_PROCESSES = 5
# Listar processos no Windows é lento (~2s); a lista é atualizada em segundo plano.
PROCESSES_REFRESH_SECONDS = 5.0


class SystemService:
    def __init__(self) -> None:
        psutil.cpu_percent(interval=None)  # a 1ª leitura é sempre 0; inicializa a medição
        self._processes: list[dict[str, Any]] = []
        self._processes_updated_at = 0.0
        self._refreshing = threading.Lock()

    def snapshot(self, include_processes: bool = False) -> dict[str, Any]:
        """`include_processes` só no menu Sistema: listar processos é pesado e, por
        disputar o processador com a animação da ilha, causaria engasgos."""
        if include_processes:
            self._refresh_processes_in_background()
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        battery = psutil.sensors_battery()
        return {
            "cpu": {"percent": psutil.cpu_percent(interval=None), "cores": psutil.cpu_count(logical=True)},
            "memory": {"percent": memory.percent, "used": memory.used, "total": memory.total},
            "disk": {"percent": disk.percent, "used": disk.used, "total": disk.total},
            "battery": None
            if battery is None
            else {"percent": round(battery.percent), "plugged": bool(battery.power_plugged)},
            "uptime_seconds": int(time.time() - psutil.boot_time()),
            "host": {"name": socket.gethostname(), "os": f"{platform.system()} {platform.release()}"},
            "processes": self._processes if include_processes else [],
        }

    def _refresh_processes_in_background(self) -> None:
        is_stale = time.monotonic() - self._processes_updated_at > PROCESSES_REFRESH_SECONDS
        if is_stale and self._refreshing.acquire(blocking=False):
            threading.Thread(target=self._refresh_processes, daemon=True).start()

    def _refresh_processes(self) -> None:
        try:
            self._processes = top_processes()
            self._processes_updated_at = time.monotonic()
        finally:
            self._refreshing.release()


def top_processes(limit: int = TOP_PROCESSES) -> list[dict[str, Any]]:
    processes = []
    for process in psutil.process_iter(["name", "memory_info"]):
        info = process.info
        if info.get("memory_info") and info.get("name"):
            processes.append({"name": info["name"], "memory": info["memory_info"].rss})
    return sorted(processes, key=lambda p: p["memory"], reverse=True)[:limit]
