"""Read the recorded DeepSeek reply only when the rebuilt request matches."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "archive"
RECORDS = ARCHIVE / "formal180" / "data"


def read_json(path):
    with open(path, encoding="utf-8") as source:
        return json.load(source)


def read_checksums():
    checksums = {}
    with open(ARCHIVE / "SHA256SUMS", encoding="utf-8") as source:
        for line in source:
            checksum, name = line.rstrip().split("  ", 1)
            checksums[ARCHIVE / name] = checksum
    return checksums


INSTRUCTIONS = read_json(ROOT / "data" / "instructions.json")
CHECKSUMS = read_checksums()


def ask(folder, step, system, question, json_mode=True):
    """Offline equivalent of a single chat call, including the two message roles."""
    path = folder / (step + ".json")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != CHECKSUMS[path]:
        raise ValueError(f"The recording has changed: {path}")

    request = INSTRUCTIONS["settings"].copy()
    request["messages"] = [
        {"role": "system", "content": system},
        {"role": "user", "content": question}
    ]
    if json_mode:
        request["response_format"] = {"type": "json_object"}

    recording = json.loads(content)
    if request != recording["request"] or recording["finish_reason"] != "stop":
        raise ValueError(f"Check the prompt or recording for {path}")
    return recording["answer"]
