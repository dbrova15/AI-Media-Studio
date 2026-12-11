"""Локальний ONNX-синтез HolosTTS із таймінгами за семплами."""

import json
from pathlib import Path
from time import perf_counter
import sys
import wave

from holos_onnx import HolosTTS
from ipa_uk import ipa
import numpy as np
import onnxruntime as ort


def open_model(bundle):
    path = Path(bundle).resolve(strict=True)
    if not (path / "holos_onnx.json").is_file():
        raise FileNotFoundError(f"Відсутній локальний маніфест HolosTTS: {path}")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return HolosTTS(path, providers=["CPUExecutionProvider"], session_options=options)


def pcm24(waveform):
    samples = np.rint(np.clip(waveform, -1, 1) * 8388607).astype("<i4")
    return samples.view("u1").reshape(-1, 4)[:, :3].tobytes()


def synthesize(model, request):
    rate = model.sample_rate
    start = perf_counter()
    cursor = 0
    cues = []
    clipped = 0
    peak = 0.0
    vocabulary = set(model.tokenizer.vocab)
    with wave.open(str(request["output"]), "wb") as output:
        output.setparams((1, 3, rate, 0, "NONE", "not compressed"))
        for segment in request["segments"]:
            phonemes = ipa(segment["prepared_text"])
            unknown = set(phonemes) - vocabulary
            if unknown:
                raise ValueError(f"HolosTTS: фонеми поза словником {''.join(sorted(unknown))!r}")
            waveform = model.generate(phonemes, voice=request["voice"], speed=request["speed"])
            if not waveform.size:
                raise ValueError(f"HolosTTS повернув порожній звук для {segment['text']!r}")
            clipped += int(np.count_nonzero(np.abs(waveform) > 1))
            peak = max(peak, float(np.max(np.abs(waveform))))
            output.writeframesraw(pcm24(waveform))
            end = cursor + waveform.size
            cues.append({"text": segment["text"], "start_ms": round(cursor * 1000 / rate),
                         "end_ms": round(end * 1000 / rate), "ipa": phonemes})
            pause = round(rate * segment.get("pause_ms", 0) / 1000)
            output.writeframesraw(bytes(pause * 3))
            cursor = end + pause
    return {"segments": cues, "duration_ms": round(cursor * 1000 / rate), "sample_rate": rate,
            "synthesis_seconds": round(perf_counter() - start, 4), "float_peak": peak,
            "samples_outside_pcm_range": clipped, "providers": model.providers}


if __name__ == "__main__":
    request = json.load(sys.stdin)
    model = open_model(request["bundle"])
    print(json.dumps(synthesize(model, request), ensure_ascii=False))
