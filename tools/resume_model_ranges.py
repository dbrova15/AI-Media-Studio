"""Докачує файл послідовним записом паралельно отриманих діапазонів."""

import argparse
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

CHUNK_BYTES = 16 * 1024**2
WORKERS = 8
ATTEMPTS = 4


def fetch_range(url, resolver, span):
    start, end = span
    size = end - start + 1
    arguments = [
        "curl.exe", *resolver, "-4", "--http1.1", "--fail", "--location", "--silent", "--show-error",
        "--connect-timeout", "15", "--max-time", "100", "--max-filesize", str(size),
        "--range", f"{start}-{end}", "--write-out", "\n%{http_code}", url,
    ]
    for attempt in range(ATTEMPTS):
        response = subprocess.run(arguments, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        data = memoryview(response.stdout)
        if len(data) == size + 4 and data[-4:].tobytes() == b"\n206":
            return data[:-4]
        if attempt + 1 < ATTEMPTS:
            time.sleep(2 * (attempt + 1))
    details = response.stderr.decode("utf-8", errors="replace").strip()
    raise OSError(f"Не вдалося отримати байти {start}–{end}. {details}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("output", type=Path)
    parser.add_argument("size", type=int)
    parser.add_argument("--resolve", action="append", default=[])
    args = parser.parse_args()
    endpoint = urlsplit(args.url)
    if endpoint.scheme != "https" or endpoint.hostname not in {"huggingface.co", "modelscope.cn"}:
        raise ValueError("Підтримуються прямі HTTPS-посилання Hugging Face та ModelScope.")
    resolver = [item for address in args.resolve for item in ("--resolve", address)]
    fetch = partial(fetch_range, args.url, resolver)
    with args.output.open("ab") as output, ThreadPoolExecutor(max_workers=WORKERS) as pool:
        position = output.tell()
        if position > args.size:
            raise ValueError("Проміжний файл більший за очікуваний.")
        while position < args.size:
            limit = min(position + CHUNK_BYTES * WORKERS, args.size)
            spans = [
                (start, min(start + CHUNK_BYTES, args.size) - 1)
                for start in range(position, limit, CHUNK_BYTES)
            ]
            for chunk in pool.map(fetch, spans):
                output.write(chunk)
                position += len(chunk)
            output.flush()
            print(f"{args.output.name}: {position}/{args.size}", flush=True)


if __name__ == "__main__":
    main()
