"""Ізольований офлайн-воркер офіційного Qwen3-TTS."""

from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
from time import perf_counter


def generate_group(model, request, pieces, prompt, torch):
    kwargs = dict(text=[piece["prepared_text"] for piece in pieces], language=request["language"],
                  non_streaming_mode=True, **request["generation"])
    try:
        if prompt is None:
            return model.generate_voice_design(instruct=request["instruct"], **kwargs)
        return model.generate_voice_clone(voice_clone_prompt=prompt * len(pieces), **kwargs)
    except torch.cuda.OutOfMemoryError:
        if len(pieces) == 1:
            raise
    # Вивільняємо тензори після виходу з обробника винятку.
    torch.cuda.empty_cache()
    middle = len(pieces) // 2
    first, rate = generate_group(model, request, pieces[:middle], prompt, torch)
    second, other_rate = generate_group(model, request, pieces[middle:], prompt, torch)
    if rate != other_rate:
        raise ValueError("Частота дискретизації змінилася всередині пакета")
    print("CUDA OOM: пакет виконано меншими групами", file=sys.stderr)
    return [*first, *second], rate


def write_take(path, pieces, waves, rate, np, sf):
    cursor, peak, cues = 0, 0.0, []
    with sf.SoundFile(path, "w", samplerate=rate, channels=1, subtype="FLOAT") as target:
        for piece, audio in zip(pieces, waves, strict=True):
            wave = np.asarray(audio, dtype=np.float32).reshape(-1)
            if not wave.size or not np.isfinite(wave).all() or float(np.max(np.abs(wave))) < 1e-6:
                raise ValueError("Модель повернула порожню або некоректну репліку")
            peak = max(peak, float(np.max(np.abs(wave))))
            end = cursor + wave.size
            cues.append({**piece, "start_ms": round(cursor * 1000 / rate), "end_ms": round(end * 1000 / rate)})
            pause = round(rate * piece["pause_ms"] / 1000)
            target.write(wave)
            target.write(np.zeros(pause, dtype=np.float32))
            cursor = end + pause
    return {"raw_path": path, "duration_ms": round(cursor * 1000 / rate), "sample_rate": rate,
            "sample_peak": peak, "segments": cues}


def main(request):
    start = perf_counter()
    import numpy as np
    import psutil
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    if not torch.cuda.is_available():
        raise RuntimeError("У середовищі Qwen3-TTS недоступна CUDA")
    model_path = Path(request["model_dir"]).resolve(strict=True)
    if not (model_path / "model.safetensors").is_file():
        raise FileNotFoundError(model_path / "model.safetensors")
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    torch.cuda.reset_peak_memory_stats()
    load_start = perf_counter()
    model = Qwen3TTSModel.from_pretrained(str(model_path), device_map="cuda:0", dtype=dtype,
                                         attn_implementation=request["attention"], local_files_only=True)
    torch.cuda.synchronize()
    load_seconds = perf_counter() - load_start
    encoding_seconds = 0.0
    prompt = None
    if request.get("reference"):
        encoding_start = perf_counter()
        reference = request["reference"]
        signal, rate = sf.read(reference["path"], dtype="float32", always_2d=True)
        prompt = model.create_voice_clone_prompt(ref_audio=(signal.mean(axis=1), rate), ref_text=reference["text"])
        torch.cuda.synchronize()
        encoding_seconds = perf_counter() - encoding_start

    takes = []
    for index, take in enumerate(request["takes"]):
        if request.get("seed") is not None:
            torch.manual_seed(request["seed"] + index)
        take_start = perf_counter()
        waves = []
        sample_rate = None
        pieces = take["segments"]
        for offset in range(0, len(pieces), request["batch_size"]):
            group = pieces[offset:offset + request["batch_size"]]
            options = {**request, "instruct": take.get("instruct", request.get("instruct"))}
            batch, rate = generate_group(model, options, group, prompt, torch)
            if sample_rate is not None and sample_rate != rate:
                raise ValueError("Частота дискретизації змінилася всередині запису")
            sample_rate = rate
            waves.extend(batch)
        torch.cuda.synchronize()
        generated = perf_counter() - take_start
        result = write_take(take["output"], pieces, waves, sample_rate, np, sf)
        result.update(id=take["id"], generation_seconds=round(generated, 3),
                      rtf=round(generated * 1000 / max(1, result["duration_ms"]), 3))
        takes.append(result)

    memory = psutil.Process().memory_info()
    return {"status": "ok", "takes": takes, "model_load_seconds": round(load_seconds, 3),
            "reference_encode_seconds": round(encoding_seconds, 3),
            "wall_seconds": round(perf_counter() - start, 3),
            "peak_allocated_vram_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
            "peak_reserved_vram_mib": round(torch.cuda.max_memory_reserved() / 2**20, 1),
            "peak_ram_mib": round(getattr(memory, "peak_wset", memory.rss) / 2**20, 1),
            "dtype": str(next(model.model.parameters()).dtype),
            "attention": model.model.config._attn_implementation,
            "gpu": torch.cuda.get_device_name(), "torch": torch.__version__}


if __name__ == "__main__":
    try:
        with redirect_stdout(sys.stderr):
            outcome = main(json.load(sys.stdin))
    except Exception as problem:
        message = str(problem)
        outcome = {"status": "error", "error": message, "type": type(problem).__name__}
    print(json.dumps(outcome, ensure_ascii=False))
