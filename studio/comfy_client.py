"""Клієнт локального HTTP API ComfyUI."""

from __future__ import annotations

import copy
import json
import logging
import mimetypes
import time
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

LOGGER = logging.getLogger(__name__)
DEFAULT_URL = "http://127.0.0.1:8188"
MAX_UPLOAD_BYTES = 95 * 1024 * 1024


class ComfyError(RuntimeError):
    """Помилка з'єднання, валідації або виконання ComfyUI."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def set_inputs(
    workflow: dict, overrides: dict[tuple[str, str], Any]
) -> dict:
    """Підставити значення, зберігаючи початковий граф і його зв'язки."""
    graph = copy.deepcopy(workflow)
    for (node_id, field), value in overrides.items():
        node_inputs = graph.get(node_id, {}).get("inputs", {})
        if field not in node_inputs:
            raise ComfyError(f"У workflow немає поля {node_id}.{field}.")
        current = node_inputs[field]
        if isinstance(current, list):
            raise ComfyError(f"Поле {node_id}.{field} під'єднане до іншого вузла.")
        if type(value) is not type(current) and not (
            isinstance(current, float) and type(value) is int
        ):
            raise ComfyError(f"Поле {node_id}.{field} очікує {type(current).__name__}.")
        node_inputs[field] = value
    return graph


class ComfyClient:
    def __init__(self, url: str = DEFAULT_URL, request_timeout: float = 25):
        endpoint = urlsplit(url)
        if (
            endpoint.scheme != "http"
            or endpoint.hostname not in {"127.0.0.1", "::1"}
            or endpoint.username is not None
            or endpoint.path not in {"", "/"}
            or endpoint.query
            or endpoint.fragment
        ):
            raise ComfyError("Дозволена лише локальна HTTP-адреса ComfyUI.")
        self.url = url.rstrip("/")
        self.timeout = request_timeout
        self.opener = build_opener(ProxyHandler({}), _NoRedirect())

    def _request(
        self, route: str, *, body: bytes | None = None, content_type: str | None = None
    ) -> bytes:
        headers = {"Content-Type": content_type} if content_type else {}
        request = Request(self.url + route, data=body, headers=headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return response.read()
        except HTTPError as exc:
            details = exc.read(4000).decode("utf-8", errors="replace")
            raise ComfyError(f"{route} повернув HTTP {exc.code}. {details}") from exc
        except (URLError, OSError) as exc:
            raise ComfyError(f"{route} недоступний. {exc}") from exc

    def _json(self, route: str, payload: dict | None = None):
        body = json.dumps(payload, allow_nan=False).encode("utf-8") if payload is not None else None
        content_type = "application/json" if body is not None else None
        try:
            return json.loads(self._request(route, body=body, content_type=content_type))
        except (ValueError, UnicodeError) as exc:
            raise ComfyError(f"Невірний JSON для {route}. {exc}") from exc

    def status(self) -> dict:
        return self._json("/system_stats")

    def queue(self) -> dict:
        return self._json("/queue")

    def upload(self, path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}:
            raise ComfyError(f"Непідтримуваний формат зображення {suffix}.")
        if not 0 < path.stat().st_size <= MAX_UPLOAD_BYTES:
            raise ComfyError("Вхідний файл має бути непорожнім і не перевищувати 95 МіБ.")
        boundary = f"Studio-{uuid4().hex}"
        filename = f"{uuid4().hex}{suffix}"
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        header = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; "
            f"filename=\"{filename}\"\r\nContent-Type: {content_type}\r\n\r\n"
        )
        body = header.encode("ascii") + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("ascii")
        response = self._request(
            "/upload/image", body=body, content_type=f"multipart/form-data; boundary={boundary}"
        )
        asset = json.loads(response)
        name = "/".join(part for part in (asset.get("subfolder"), asset.get("name")) if part)
        if not asset.get("name"):
            raise ComfyError("Сервер не повернув ім'я завантаженого зображення.")
        LOGGER.info("Зображення завантажено як %s", name)
        return name

    def submit(self, workflow: dict, *, prompt_id: str | None = None) -> str:
        if not workflow or any(
            not isinstance(node, dict) or not {"class_type", "inputs"} <= node.keys()
            for node in workflow.values()
        ):
            raise ComfyError("Потрібен workflow у форматі ComfyUI API.")
        request = {"prompt": workflow, "client_id": str(uuid4())}
        if prompt_id is not None:
            request["prompt_id"] = prompt_id
        ticket = self._json("/prompt", request)
        if ticket.get("node_errors"):
            LOGGER.warning("ComfyUI пропустив частину графа: %s", ticket["node_errors"])
        if not ticket.get("prompt_id"):
            raise ComfyError(f"ComfyUI не повернув prompt_id. {ticket}")
        LOGGER.info("У черзі %s", ticket["prompt_id"])
        return ticket["prompt_id"]

    def history(self, prompt_id: str) -> dict | None:
        history = self._json(f"/history/{quote(prompt_id, safe='')}")
        return history.get(prompt_id)

    def wait(self, prompt_id: str, timeout: float = 900, interval: float = 2) -> dict:
        if timeout <= 0 or interval <= 0:
            raise ComfyError("Дедлайн і період опитування мають бути додатними.")
        deadline = time.monotonic() + timeout
        last_state = None
        while time.monotonic() < deadline:
            result = self.history(prompt_id)
            if result:
                status = result.get("status", {})
                if status.get("completed") and status.get("status_str") == "success":
                    LOGGER.info("Виконано %s", prompt_id)
                    return result
                messages = status.get("messages", [])
                failures = [item for item in messages if item[0] in {"execution_error", "execution_interrupted"}]
                raise ComfyError(f"Помилка виконання {prompt_id}. {failures or status}")
            queue = self.queue()
            state = next(
                (
                    key for key in ("queue_running", "queue_pending")
                    if any(item[1] == prompt_id for item in queue.get(key, []))
                ),
                "очікується історія",
            )
            if state != last_state:
                LOGGER.info("%s — %s", prompt_id, state)
                last_state = state
            time.sleep(max(0, min(interval, deadline - time.monotonic())))
        raise ComfyError(f"Минув час очікування {prompt_id}. Перевірте історію за цим ID.")

    def download(self, result: dict, destination: Path) -> list[Path]:
        """Завантажити файли output в окрему теку для одного запуску."""
        destination.mkdir(parents=True, exist_ok=False)
        paths = []
        for node, outputs in result.get("outputs", {}).items():
            for value in outputs.values():
                for asset in value if isinstance(value, list) else ():
                    if not isinstance(asset, dict) or asset.get("type") != "output":
                        continue
                    filename = asset["filename"]
                    name = PureWindowsPath(filename).name
                    if filename != name or name in {"", ".", ".."} or ":" in name:
                        raise ComfyError("ComfyUI повернув неприпустиме ім'я файла.")
                    query = urlencode({key: asset.get(key, "") for key in ("filename", "subfolder", "type")})
                    path = destination / f"result-{len(paths) + 1:02d}-{name}"
                    content = self._request(f"/view?{query}")
                    if not content:
                        raise ComfyError(f"Порожній файл від вузла {node}.")
                    with path.open("xb") as output:
                        output.write(content)
                    paths.append(path)
        if not paths:
            raise ComfyError("У результаті немає збережених файлів ComfyUI.")
        return paths
