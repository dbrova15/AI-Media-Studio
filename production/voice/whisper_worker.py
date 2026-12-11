"""Локальне розпізнавання мовлення з таймінгами слів."""

import json
import sys
import wave

from faster_whisper import WhisperModel
import numpy as np


def transcribe(request):
    model = WhisperModel(request["model"], device="cpu", compute_type="int8",
                         local_files_only=True, cpu_threads=4)
    with wave.open(request["audio"], "rb") as source:
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
    samples = samples.astype(np.float32) / 32768.0
    segments, info = model.transcribe(samples, language=request.get("language"),
                                      word_timestamps=True, vad_filter=False)
    cues = [
        {"text": segment.text.strip(), "start_ms": round(segment.start * 1000),
         "end_ms": round(segment.end * 1000),
         "words": [{"text": word.word.strip(), "start_ms": round(word.start * 1000),
                    "end_ms": round(word.end * 1000), "probability": word.probability}
                   for word in segment.words or []]}
        for segment in segments
    ]
    return {"language": info.language, "duration_ms": round(info.duration * 1000), "segments": cues}


if __name__ == "__main__":
    print(json.dumps(transcribe(json.load(sys.stdin)), ensure_ascii=False))
