"""Синтез, розпізнавання і файли субтитрів."""

import json
from pathlib import Path
import tempfile

from .runtime import PRODUCTION, read_json, run, tool, write_json


HOME_DIR = PRODUCTION / "voice"


def voices():
    return read_json(HOME_DIR / "voices.json")["voices"]


def worker(engine, request):
    python = HOME_DIR / f".{engine}" / "Scripts" / "python.exe"
    result = run([python, "-X", "utf8", HOME_DIR / f"{engine}_worker.py"],
                 stdin=json.dumps(request), capture=True)
    return json.loads(result)


def speak(narration, output):
    voice_id = narration["voice"]
    model = HOME_DIR / "models" / "piper" / voice_id / (voices()[voice_id]["model"] + ".onnx")
    rate = narration.get("rate", 1.0)
    segments = narration["segments"]
    if not 0.5 <= rate <= 2 or not segments:
        raise ValueError("Потрібні сегменти та швидкість від 0,5 до 2")
    if any(not item["text"].strip() or not 0 <= item.get("pause_ms", 0) <= 60000
           for item in segments):
        raise ValueError("Потрібен непорожній текст і пауза від 0 до 60000 мс")
    request = {**narration, "model": str(model), "output": str(output)}
    if "speaker_id" in narration:
        speakers = read_json(str(model) + ".json")["num_speakers"]
        if not 0 <= narration["speaker_id"] < speakers:
            raise ValueError(f"{voice_id}: допустимі ID голосів від 0 до {speakers - 1}")
    result = worker("piper", request)
    write_json(Path(output).with_suffix(".json"), result)
    return result


def transcribe(audio, language=None):
    with tempfile.TemporaryDirectory() as scratch:
        pcm = Path(scratch) / "input.wav"
        run([tool("ffmpeg"), "-v", "error", "-n", "-i", audio, "-vn", "-ac", "1", "-ar", "16000",
             "-c:a", "pcm_s16le", pcm])
        return worker("whisper", {"model": str(HOME_DIR / "models/whisper-base"),
                                  "audio": str(pcm), "language": language})


def timestamp(milliseconds, separator):
    seconds, milliseconds = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{milliseconds:03d}"


def subtitles(prefix, cues):
    for extension, separator in (("srt", ","), ("vtt", ".")):
        blocks = [
            f"{index}\n{timestamp(cue['start_ms'], separator)} --> "
            f"{timestamp(cue['end_ms'], separator)}\n{cue['text'].strip()}"
            for index, cue in enumerate(cues, 1) if cue["end_ms"] > cue["start_ms"]
        ]
        header = "WEBVTT\n\n" if extension == "vtt" else ""
        Path(f"{prefix}.{extension}").write_text(header + "\n\n".join(blocks) + "\n", encoding="utf-8")
