"""Reproduce trace-quality checks using local JSONL or Polar snapshots.

No network calls or command execution. Inputs are data, never instructions.
"""
import argparse
import json
import math
from pathlib import Path
from collections import Counter


def read_jsonl(path):
    with path.open(encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            if line.strip():
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError("expected object")
                    yield row
                except ValueError as exc:
                    raise ValueError(f"Invalid JSONL at line {number}") from exc


def collect(root):
    """Convert a simple cumulative Polar session into one trace per directory.

    Production collection also handles context resets and multi-chain sessions.
    This demonstration rejects incompatible prefixes rather than joining them.
    """
    for directory in sorted(root.rglob("completions")):
        records = [json.loads(file.read_text(encoding="utf-8"))
                   for file in sorted(directory.glob("[0-9][0-9][0-9][0-9]-*.json"))]
        if not records:
            continue
        histories = [record["original_request"]["messages"] for record in records]
        if any(current[:len(previous)] != previous
               for previous, current in zip(histories, histories[1:])):
            raise ValueError(f"Context reset in {directory.name}; split chains first")
        last = records[-1]
        response = last["response"]["choices"][0]["message"]
        yield {"task_id": last.get("task_id"), "messages": [*histories[-1], response],
               "meta_info": {"reward": last.get("reward")},
               "source": "polar"}


def outcome(row):
    meta = row.get("meta_info") or {}
    for value in (row.get("resolved"), meta.get("resolved"), meta.get("reward")):
        if isinstance(value, bool):
            return "resolved" if value else "unresolved"
        if isinstance(value, (int, float)) and math.isfinite(value):
            return "resolved" if value > 0 else "unresolved"
    return "unknown"


def analyze(row):
    messages = row.get("messages")
    if not isinstance(messages, list):
        return {"outcome": outcome(row), "errors": ["invalid_messages"],
                "messages": 0, "structured_calls": 0, "command_entries": 0,
                "reasoning_present": False, "reasoning_chars": 0}
    errors = []
    pending = set()
    seen = set()
    structured = commands = reasoning_chars = 0
    for message in messages:
        if not isinstance(message, dict):
            errors.append("invalid_message")
            continue
        role = message.get("role")
        if role not in {"system", "user", "assistant", "tool", "developer"}:
            errors.append("invalid_role")
        if role == "assistant":
            reasoning = message.get("reasoning_content") or ""
            if isinstance(reasoning, str):
                reasoning_chars += len(reasoning)
            calls = message.get("tool_calls") or []
            if not isinstance(calls, list):
                errors.append("invalid_tool_calls")
                calls = []
            structured += len(calls)
            for call in calls:
                call_id = call.get("id") if isinstance(call, dict) else None
                if not isinstance(call_id, str) or not call_id or call_id in seen:
                    errors.append("invalid_or_duplicate_call_id")
                    continue
                seen.add(call_id)
                pending.add(call_id)
            content = message.get("content")
            if isinstance(content, str):
                try:
                    body = json.loads(content)
                except ValueError:
                    body = None
                if isinstance(body, dict) and isinstance(body.get("commands"), list):
                    commands += len(body["commands"])
        if role == "tool":
            call_id = message.get("tool_call_id")
            if isinstance(call_id, str) and call_id in pending:
                pending.remove(call_id)
            else:
                errors.append("orphan_tool_result")
    if pending:
        errors.append("missing_tool_result")
    if not messages:
        errors.append("empty_dialogue")
    return {"outcome": outcome(row), "errors": sorted(set(errors)),
            "messages": len(messages), "structured_calls": structured,
            "command_entries": commands, "reasoning_present": reasoning_chars > 0,
            "reasoning_chars": reasoning_chars}


def evaluate(rows):
    counts = Counter()
    errors = Counter()
    for row in rows:
        result = analyze(row)
        counts["traces"] += 1
        counts[result["outcome"]] += 1
        for key in ("messages", "structured_calls", "command_entries", "reasoning_chars"):
            counts[key] += result[key]
        counts["with_reasoning"] += result["reasoning_present"]
        counts["with_errors"] += bool(result["errors"])
        errors.update(result["errors"])
    total = counts["traces"]
    labeled = counts["resolved"] + counts["unresolved"]
    return {"counts": dict(counts),
            "resolved_rate_labeled": counts["resolved"] / labeled if labeled else None,
            "reasoning_coverage": counts["with_reasoning"] / total if total else None,
            "error_coverage": counts["with_errors"] / total if total else None,
            "error_types": dict(errors)}


def split(rows, destination):
    """Write reviewed outcomes to a new directory, preserving original records."""
    destination.mkdir(parents=True, exist_ok=False)
    handles = {}
    try:
        for status in ("resolved", "unresolved", "unknown"):
            handles[status] = (destination / f"{status}.jsonl").open("x", encoding="utf-8")
        for row in rows:
            handles[outcome(row)].write(json.dumps(row, ensure_ascii=False) + "\n")
            yield row
    finally:
        for handle in handles.values():
            handle.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--polar", action="store_true")
    parser.add_argument("--split-dir", type=Path, help="Write outcome groups to a new local directory")
    args = parser.parse_args()
    rows = collect(args.input) if args.polar else read_jsonl(args.input)
    if args.split_dir:
        rows = split(rows, args.split_dir)
    print(json.dumps(evaluate(rows), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
