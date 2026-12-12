"""Ізольований синтез SFX з обліком часу декодера."""

from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback
from unittest.mock import patch

from production.music.stable_audio_3.worker import editing_args, offline

from ..runtime import file_hash
from .models import profile_for, snapshot_for


MIB = 1024 ** 2


def load(profile):
    device = profile["device"]
    if device == "cpu":
        # Код upstream обирає FlashAttention за доступністю імпорту, хоча його ядра працюють на CUDA.
        sys.modules["flash_attn"] = None
    import stable_audio_3
    from stable_audio_3.model_configs import all_models
    import torch
    import torchaudio

    versions = {"python": sys.version.split()[0], "torch": torch.__version__,
                "torchaudio": torchaudio.__version__}
    if device == "cuda":
        import flash_attn

        versions.update(cuda=torch.version.cuda, flash_attention=flash_attn.__version__,
                        compute_capability=list(torch.cuda.get_device_capability()))
        if torch.cuda.mem_get_info()[0] < profile["min_free_vram_mib"] * MIB:
            raise RuntimeError(f"Бракує вільної VRAM для {profile['model']}.")
    else:
        torch.set_num_threads(max(1, min(6, (os.cpu_count() or 2) // 2)))
    if any(profile[field] != value for field, value in versions.items()):
        raise RuntimeError(f"Ревізії бібліотек відрізняються від профілю: {versions}")
    source = Path(stable_audio_3.__file__).resolve().parents[1]
    if (source.name != f"stable-audio-3-{profile['code_revision']}"
            or file_hash(source / "uv.lock") != profile["lockfile_sha256"]):
        raise RuntimeError("Код або lockfile Stable Audio відрізняються від зафіксованої ревізії.")
    snapshot, _, manifest = snapshot_for(profile)
    config, checkpoint = map(Path, all_models[profile["model"]].resolve())
    if config.parent != snapshot or checkpoint.parent != snapshot:
        raise RuntimeError("Офлайн-кеш Stable Audio вказує на іншу ревізію.")
    for row in manifest["artifacts"]:
        path = snapshot / row["file"]
        if path.stat().st_size != row["bytes"] or file_hash(path) != row["sha256"]:
            raise RuntimeError(f"Розмір або SHA-256 не збігається: {path}")
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    started = perf_counter()
    model = stable_audio_3.StableAudioModel.from_pretrained(profile["model"], device=device)
    if device == "cuda":
        torch.cuda.synchronize()
    load_seconds = perf_counter() - started
    peak = torch.cuda.max_memory_reserved() / MIB if device == "cuda" else None
    return model, {**versions, "load_seconds": load_seconds, "load_peak_vram_mib": peak,
                   "device": device, "code_revision": profile["code_revision"],
                   "cpu_threads": torch.get_num_threads() if device == "cpu" else None}


def generate(model, request, folder):
    import numpy as np
    import soundfile as sf
    import torch

    rate = model.model.sample_rate
    extras, provenance = editing_args(request, rate)
    decode = model.model.pretransform.decode
    intervals = []
    cuda = model.device == "cuda"

    def measured_decode(*args, **kwargs):
        if cuda:
            torch.cuda.synchronize()
        start = perf_counter()
        result = decode(*args, **kwargs)
        if cuda:
            torch.cuda.synchronize()
        intervals.append(perf_counter() - start)
        return result

    if cuda:
        torch.cuda.reset_peak_memory_stats()
    start = perf_counter()
    with torch.inference_mode(), patch.object(model.model.pretransform, "decode", measured_decode):
        output = model.generate(
            prompt=request["prompt"], duration=request["duration"], seed=request["seed"],
            steps=request["steps"], chunked_decode=True, **extras,
        )
    if cuda:
        torch.cuda.synchronize()
    total_seconds = perf_counter() - start
    if output.shape != (1, 2, int(rate * request["duration"])) or rate != 44100:
        raise ValueError(f"Неочікувана форма виходу {tuple(output.shape)}, {rate} Гц.")
    audio = output[0].T.cpu().contiguous().numpy()
    if not np.isfinite(audio).all():
        raise ValueError("Модель повернула NaN або Inf.")
    start = perf_counter()
    sf.write(folder / "Raw.wav", audio, rate, subtype="FLOAT")
    if not np.array_equal(sf.read(folder / "Raw.wav", dtype="float32", always_2d=True)[0], audio):
        raise RuntimeError("Запис Raw змінив відліки.")
    if "reference" in request and file_hash(request["reference"]) != request["reference_sha256"]:
        raise ValueError("Референс змінився під час синтезу.")
    return {**provenance, "generation_seconds": total_seconds,
            "decode_seconds": sum(intervals) if intervals else None,
            "synthesis_seconds": total_seconds - sum(intervals) if intervals else None,
            "write_seconds": perf_counter() - start, "actual_seconds": len(audio) / rate,
            "peak_reserved_vram_mib": torch.cuda.max_memory_reserved() / MIB if cuda else None}


def main():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
    sys.addaudithook(offline)
    profile = profile_for(*sys.argv[1:])
    protocol = sys.stdout
    print(json.dumps({"pid": os.getpid()}), file=protocol, flush=True)
    model = None
    with redirect_stdout(sys.stderr):
        for line in sys.stdin:
            frame = json.loads(line)
            try:
                cold = model is None
                if cold:
                    model, runtime = load(profile)
                result = generate(model, frame["parameters"], Path(frame["folder"]))
                result.update(ok=True, runtime=runtime, cold=cold,
                              load_seconds=runtime["load_seconds"] if cold else 0)
            except Exception as error:
                traceback.print_exc()
                print(json.dumps({"ok": False, "type": type(error).__name__, "error": str(error)}),
                      file=protocol, flush=True)
                return 1
            print(json.dumps(result), file=protocol, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
