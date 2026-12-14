"""Run the three fixed memory conditions against DeepSeek's official chat service."""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx

from memory_rules import FrozenMemory, INVERSE, STAR, exam_requests


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "deepseek_A_ablation"
API = "https://api.deepseek.com"


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def main():
    rubric = (OUT / "rubric.md").read_bytes()
    saved = json.loads((ROOT / "example_A/frozen_memory.json").read_text(encoding="utf-8"))
    (star,) = saved["rules"]
    if star not in STAR["A"]:
        raise ValueError("Expected a frozen star rule for workbook A")
    memories = {"both": (INVERSE[0], star), "star_only": (star,), "inverse_only": (INVERSE[0],)}
    raw = OUT / "responses"
    raw.mkdir(exist_ok=True)
    headers = {"Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]}
    with httpx.Client(base_url=API, headers=headers, timeout=90, follow_redirects=False) as client:
        # Inspect available models before the first exam. Never switch between exam items.
        listing = client.get("/models")
        listing.raise_for_status()
        offered = {m["id"] for m in listing.json()["data"]}
        model = next((m for m in ("deepseek-flash", "deepseek-v4-flash", "deepseek-chat") if m in offered), None)
        if model is None:
            raise RuntimeError("No supported official conversational model in model inventory")
        settings = {"model": model, "temperature": 0, "max_tokens": 1024, "stream": False}
        if model != "deepseek-chat":
            settings["thinking"] = {"type": "disabled"}
        manifest_path = OUT / "protocol.json"
        manifest = {"endpoint": API + "/chat/completions", "settings": settings, "workbook": "A",
                    "memories": memories, "rubric_sha256": hashlib.sha256(rubric).hexdigest()}
        if manifest_path.exists():
            if json.loads(manifest_path.read_text(encoding="utf-8")) != json.loads(json.dumps(manifest)):
                raise ValueError("Saved protocol differs from the selected model, memory or rubric")
        else:
            save(manifest_path, manifest)
        for condition, rules in memories.items():
            for qid, req in exam_requests(FrozenMemory(rules)).items():
                target = raw / f"{condition}-{qid}.json"
                body = {**settings, **req}
                if target.exists():
                    prior = json.loads(target.read_text(encoding="utf-8"))
                    if prior["request"] != body or not prior.get("response_id"):
                        raise ValueError("Saved result differs from this run")
                    continue
                response = client.post("/chat/completions", json=body)
                response.raise_for_status()
                data = response.json()
                choice = data["choices"][0]
                answer = choice["message"]["content"]
                record = {"condition": condition, "qid": qid, "request": body,
                          "response_id": data["id"], "model_returned": data["model"],
                          "created": data.get("created"), "received_utc": datetime.now(timezone.utc).isoformat(),
                          "finish_reason": choice["finish_reason"], "answer": answer, "usage": data.get("usage")}
                save(target, record)
                if choice["finish_reason"] != "stop" or not answer:
                    raise RuntimeError(f"Incomplete answer recorded for {condition}/{qid}")
                print(f"{condition}/{qid}  {data['model']}  {choice['finish_reason']}  {len(answer)} chars", flush=True)


if __name__ == "__main__":
    main()
