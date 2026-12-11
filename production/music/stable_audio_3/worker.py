"""Ізольований офлайн-процес Stable Audio 3 Medium."""

from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from studio.production.runtime import file_hash, read_json


MIB = 1024 ** 2


def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError(f"Мережевий виклик {event} у воркері Stable Audio.")


def load(profile):
    import flash_attn
    import stable_audio_3
    import torch
    import torchaudio
    from stable_audio_3.model_configs import all_models

    versions = dict(python=sys.version.split()[0], torch=torch.__version__,
                    torchaudio=torchaudio.__version__, cuda=torch.version.cuda,
                    flash_attention=flash_attn.__version__,
                    compute_capability=list(torch.cuda.get_device_capability()))
    if any(profile[field] != version for field, version in versions.items()):
        raise RuntimeError(f"Версії CUDA-середовища відрізняються від профілю: {versions}")
    source = Path(stable_audio_3.__file__).resolve().parents[1]
    if (source.name != f"stable-audio-3-{profile['code_revision']}"
            or file_hash(source / "uv.lock") != profile["lockfile_sha256"]):
        raise RuntimeError("Код або lockfile Medium відрізняються від зафіксованої ревізії.")
    config, checkpoint = map(Path, all_models["medium"].resolve())
    snapshot = config.parent
    if snapshot.name != profile["revision"] or checkpoint.parent != snapshot:
        raise RuntimeError("Офлайн-кеш Medium вказує на іншу ревізію.")
    manifest = read_json(HERE / "snapshot.json")
    for entry in manifest["artifacts"]:
        path = snapshot / entry["file"]
        if path.stat().st_size != entry["bytes"] or file_hash(path) != entry["sha256"]:
            raise RuntimeError(f"Контрольна сума або розмір не збігаються: {entry['file']}.")
    if torch.cuda.mem_get_info()[0] < profile["min_free_vram_mib"] * MIB:
        raise RuntimeError("Бракує вільної VRAM для завантаження Medium.")
    torch.cuda.reset_peak_memory_stats()
    started = perf_counter()
    model = stable_audio_3.StableAudioModel.from_pretrained("medium", device="cuda")
    torch.cuda.synchronize()
    return model, {**versions, "load_seconds": round(perf_counter() - started, 3),
                   "load_peak_vram_mib": round(torch.cuda.max_memory_reserved() / MIB, 1)}


def editing_args(request, rate):
    method = request["method"]
    if method == "text_to_audio":
        return {}, {}
    import soundfile as sf
    import torch

    source = Path(request["reference"])
    if file_hash(source) != request["reference_sha256"]:
        raise ValueError("Референс змінився перед синтезом.")
    pcm, native_rate = sf.read(source, dtype="float32", always_2d=True)
    audio = native_rate, torch.from_numpy(pcm.T.copy())
    source_seconds = len(pcm) / native_rate
    metadata = {"source_seconds": source_seconds, "source_sample_rate": native_rate,
                "reference_sha256": request["reference_sha256"]}
    if method == "audio_to_audio":
        return {"init_audio": audio, "init_noise_level": request["init_noise_level"]}, metadata
    if method == "continuation":
        begin, end = source_seconds, request["duration"]
    else:
        begin, end = request["mask_start_seconds"], request["mask_end_seconds"]
    valid = 0 <= begin < end <= request["duration"]
    if not valid or (method == "inpainting" and (end > source_seconds or abs(request["duration"] - source_seconds) > 1 / rate)):
        raise ValueError("Маска або довжина результату виходить за межі джерела.")
    extras = {"inpaint_audio": audio, "inpaint_mask_start_seconds": begin, "inpaint_mask_end_seconds": end}
    metadata["mask_samples"] = [int(begin * rate), int(end * rate)]
    return extras, metadata


def generate(model, request, folder):
    import numpy as np
    import soundfile as sf
    import torch
    from studio.production.music.stable_quality import analyze

    rate = model.model.sample_rate
    extra, provenance = editing_args(request, rate)
    torch.cuda.reset_peak_memory_stats()
    started = perf_counter()
    with torch.inference_mode():
        output = model.generate(
            prompt=request["prompt"], duration=request["duration"], seed=request["seed"],
            steps=request["inference_steps"], batch_size=1, chunked_decode=request["chunked_decode"], **extra,
        )
    torch.cuda.synchronize()
    generation_seconds = perf_counter() - started
    samples = int(request["duration"] * rate)
    if rate != 44100 or output.shape != (1, 2, samples) or output.dtype != torch.float32:
        raise ValueError(f"Medium повернув {tuple(output.shape)}, {output.dtype}, {rate} Гц.")
    pcm = output[0].T.cpu().contiguous().numpy()
    if not np.isfinite(pcm).all() or not np.any(np.abs(pcm) >= .0031622777):
        raise ValueError("Вихід Medium не має активного сигналу або містить NaN/Inf.")
    raw = folder / "Raw.wav"
    sf.write(raw, pcm, rate, subtype="FLOAT")
    if not np.array_equal(sf.read(raw, dtype="float32", always_2d=True)[0], pcm):
        raise RuntimeError("Запис Raw змінив відліки.")
    analysis = analyze(folder)
    if "reference" in request and file_hash(request["reference"]) != request["reference_sha256"]:
        raise ValueError("Референс змінився під час синтезу.")
    return {**provenance, "generation_seconds": round(generation_seconds, 3),
            "rtf": round(generation_seconds / analysis["raw"]["seconds"], 4),
            "peak_reserved_vram_mib": round(torch.cuda.max_memory_reserved() / MIB, 1)}


def main():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
    sys.addaudithook(offline)
    profile = read_json(HERE / "profile.json")
    protocol = sys.stdout
    print(json.dumps({"pid": os.getpid()}), file=protocol, flush=True)
    model = None
    with redirect_stdout(sys.stderr):
        for line in sys.stdin:
            request = json.loads(line)
            try:
                cold = model is None
                if cold:
                    model, runtime = load(profile)
                result = generate(model, request["parameters"], Path(request["folder"]))
                result.update(ok=True, runtime={**runtime, "cold": cold},
                              load_seconds=runtime["load_seconds"] if cold else 0)
                print(json.dumps(result), file=protocol, flush=True)
            except Exception as error:
                traceback.print_exc()
                print(json.dumps({"ok": False, "type": type(error).__name__, "error": str(error)}),
                      file=protocol, flush=True)
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
