"""Синтез PCM і таймінги за кількістю згенерованих семплів."""

import json
from pathlib import Path
import sys
import wave

from piper_tts import PhonemeType, PiperVoice, SynthesisConfig


def model_text(text, config):
    if config.phoneme_type != PhonemeType.TEXT:
        return text
    # Деякі текстові моделі Piper пропускають літери, яких немає у словнику.
    supported = config.phoneme_id_map
    return "".join(char.lower() if char not in supported and char.lower() in supported else char
                   for char in text)


def synthesize(request):
    model = Path(request["model"])
    voice = PiperVoice.load(model)
    rate = voice.config.sample_rate
    config = SynthesisConfig(
        speaker_id=request.get("speaker_id"), length_scale=1 / request.get("rate", 1.0)
    )
    cursor = 0
    segments = []
    with wave.open(request["output"], "wb") as output:
        output.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        for segment in request["segments"]:
            text = segment["text"]
            start = cursor
            for chunk in voice.synthesize(model_text(text, voice.config), syn_config=config):
                samples = chunk.audio_int16_bytes
                output.writeframesraw(samples)
                cursor += len(samples) // 2
            if cursor == start:
                raise ValueError(f"Порожній результат для сегмента {text!r}")
            segments.append({"text": text, "start_ms": round(start * 1000 / rate),
                             "end_ms": round(cursor * 1000 / rate)})
            silence = round(rate * segment.get("pause_ms", 0) / 1000)
            output.writeframesraw(bytes(silence * 2))
            cursor += silence
    return {"segments": segments, "duration_ms": round(cursor * 1000 / rate), "sample_rate": rate}


if __name__ == "__main__":
    print(json.dumps(synthesize(json.load(sys.stdin)), ensure_ascii=False))
