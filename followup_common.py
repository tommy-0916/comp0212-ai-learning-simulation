"""Run and audit independent official chat calls with resumable on-disk receipts."""
import hashlib
import json
import os
import time
from pathlib import Path

import httpx

from run_full6 import API, ARMS, SETTINGS, call, messages, save

OUT = Path(__file__).resolve().parent / "followup"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lock(path, spec):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        if read(path) != json.loads(json.dumps(spec)):
            raise ValueError(f"Existing specification differs: {path}")
        return
    save(path, spec)


def client():
    key = os.environ["DEEPSEEK_API_KEY"]
    if API != "https://api.deepseek.com":
        raise ValueError("Unexpected host")
    return httpx.Client(base_url=API, headers={"Authorization": "Bearer " + key},
                        timeout=120, follow_redirects=False)


def ask(conn, dest, name, prompt, as_json=True):
    dest.mkdir(exist_ok=True, parents=True)
    for attempt in range(4):
        try:
            return call(conn, dest, name, prompt, as_json)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (httpx.ConnectTimeout, httpx.ConnectError):
            if attempt == 3:
                raise
        time.sleep(2 ** (attempt + 1))


def rule_from(raw):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {"rule"}:
        raise ValueError("Check the stored rule response")
    rule = obj["rule"]
    if rule is not None and (not isinstance(rule, str) or not rule.strip()):
        raise ValueError("Check the stored rule text")
    return rule


def exam_prompt(system, rule, question):
    return messages(system + "\nYour exam memory:\n" + (rule or "(empty)"), question)
