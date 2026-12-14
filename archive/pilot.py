"""Run the learning model, constrain the memory writer, and prepare an exam."""

import argparse
import json
import os
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from dynamics import SkillValues, simulate
from memory_rules import canonical_memory, exam_requests, memory_request, validate_memory


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def request_live_memory(request, model):
    """The sole remote call receives only the memory writer's request."""
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Set OPENAI_API_KEY to use --model, or import a writer reply with --reply.")
    try:
        from openai import APIError, OpenAI
    except ImportError as exc:
        raise ValueError("The optional --model route requires the openai Python package.") from exc
    try:
        with OpenAI(timeout=45, max_retries=0) as client:
            completion = client.chat.completions.create(model=model, **request)
    except APIError as exc:
        raise ValueError(f"Memory request failed ({type(exc).__name__}).") from exc
    choice = completion.choices[0] if completion.choices else None
    if (choice is None or choice.finish_reason != "stop" or
            getattr(choice.message, "refusal", None) or not choice.message.content):
        raise ValueError("The memory writer did not return a complete rule object.")
    return choice.message.content, completion.model


def build_parser():
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--workbook", choices=("A", "B"), required=True)
    shared.add_argument("--condition", choices=("materials", "general_ai", "ai_tutor"),
                        required=True, help="Practice condition to which the supplied rates apply.")
    shared.add_argument("--seed", type=int, required=True, help="Exam memory draw seed.")
    shared.add_argument("--initial", type=float, nargs=2, metavar=("INVERSE", "STAR"),
                        default=(0.2, 0.2), help="Initial masteries (default: 0.2 0.2).")
    shared.add_argument("--rates", type=float, nargs=2, metavar=("INVERSE", "STAR"),
                        required=True, help="Assumed rates per unit of practice time.")
    shared.add_argument("--duration", type=float, default=1.0,
                        help="Time per practice item in the same units as the rates (default: 1).")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare", parents=[shared],
                        help="Print only the constrained memory writer request.")
    freeze = commands.add_parser("freeze", parents=[shared],
                                 help="Validate the writer response and prepare three isolated exam requests.")
    freeze.add_argument("--out", type=Path, required=True, help="New directory to publish the run into.")
    writer = freeze.add_mutually_exclusive_group(required=True)
    writer.add_argument("--reply", type=Path, help="UTF-8 file containing the writer's raw JSON object.")
    writer.add_argument("--model", help="Call a Chat Completions model supporting strict JSON Schema.")
    writer.add_argument("--canonical", action="store_true", help="Use fixed rule wording as an offline control.")
    return parser


def run(args):
    initial, rates = SkillValues(*args.initial), SkillValues(*args.rates)
    learning = simulate(initial, rates, args.duration, args.seed)
    available = tuple(d.skill for d in learning.draws if d.available)
    request = memory_request(args.workbook, available)
    if args.command == "prepare":
        print(json.dumps(request, indent=2, ensure_ascii=False))
        return

    dest = args.out
    if dest.exists():
        raise ValueError(f"Run directory already exists: {dest}. Choose a new directory.")
    if args.reply is not None:
        raw = args.reply.read_text(encoding="utf-8-sig")
        memory = validate_memory(args.workbook, available, raw)
        writer_info = {"mode": "imported_reply"}
    elif args.canonical:
        memory = canonical_memory(args.workbook, available)
        writer_info = {"mode": "canonical_offline"}
        raw = None
    elif not available:
        raw = "{}"
        memory = validate_memory(args.workbook, available, raw)
        writer_info = {"mode": "empty_set_no_model_call"}
    else:
        raw, returned_model = request_live_memory(request, args.model)
        memory = validate_memory(args.workbook, available, raw)
        writer_info = {"mode": "live_api", "model": returned_model}

    audit = {
        "workbook": args.workbook, "condition": args.condition, "seed": args.seed,
        "initial": asdict(initial), "assumed_rates": asdict(rates), "time_per_item": args.duration,
        "learning": asdict(learning), "writer": writer_info,
    }
    questions = exam_requests(memory)
    # Validate and build everything before publishing any part of the run.
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
        pending = Path(staging) / "run"
        pending.mkdir()
        save_json(pending / "audit.json", audit)
        save_json(pending / "writer_request.json", request)
        if raw is not None:
            save_json(pending / "writer_reply.json", json.loads(raw))
        save_json(pending / "frozen_memory.json", {"rules": memory.rules})
        (pending / "exam").mkdir()
        for qid, body in questions.items():
            save_json(pending / "exam" / f"{qid}.json", body)
        pending.rename(dest)
    print(f"Saved one frozen memory and {len(questions)} exam requests to {dest}.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cli = build_parser()
    try:
        run(cli.parse_args())
    except (ValueError, OSError) as error:
        cli.exit(2, f"{error}\n")
