"""Викликає обробку SFX з наявними NumPy та libsndfile."""

import json

from ..runtime import ROOT, run
from ..stable_audio.runtime import python_path, runtime_paths


def audio_operation(operation, source, output, options):
    python = python_path(runtime_paths()[0])
    if not python.is_file():
        raise FileNotFoundError(f"SFX Processor потребує встановленого Stable Audio: {python}")
    return json.loads(run([python, "-X", "utf8", "-B", "-m", "studio.production.sfx.processor",
                           operation, source, output], stdin=json.dumps(options), cwd=ROOT, capture=True))
