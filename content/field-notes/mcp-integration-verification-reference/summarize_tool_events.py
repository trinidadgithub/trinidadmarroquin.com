#!/usr/bin/env python3
"""Summarize saved JSONL structure and tool events without emitting payloads.

An event count is not an execution count. No remote calls or policy evaluation.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys


def optional_object(value, label, number):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"line {number}: {label} must be an object")
    return value


def optional_string(value, label, number):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"line {number}: {label} must be a string")
    return value


def summarize(lines):
    types = Counter()
    shapes = Counter()
    tools = Counter()
    timeline = []
    records = 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            # Do not copy malformed lines, which may contain credentials, into errors.
            raise ValueError(f"line {number}: invalid JSON") from None
        if not isinstance(event, dict):
            raise ValueError(f"line {number}: expected an event object")
        part = optional_object(event.get("part"), "part", number)
        kind = optional_string(event.get("type"), "type", number)
        part_kind = optional_string(part.get("type"), "part.type", number)
        tool = optional_string(part.get("tool", event.get("tool")), "tool", number)
        records += 1
        types[kind or "not_recorded"] += 1
        shapes[(kind, part_kind)] += 1
        if kind not in {"tool", "tool_use", "tool_result"} and part_kind != "tool" and tool is None:
            continue
        state = optional_object(part.get("state", event.get("state")), "state", number)
        status = optional_string(state.get("status"), "state.status", number)
        error_present = None
        if "error" in state:
            error_present = state["error"] is not None
        elif "error" in event:
            error_present = event["error"] is not None
        tools[tool or "not_recorded"] += 1
        timeline.append({"line": number, "event_type": kind, "part_type": part_kind,
                         "tool": tool, "status": status, "error_present": error_present})
    if not records:
        raise ValueError("empty capture: no JSON event objects")
    return {
        "records": records,
        "type_counts": dict(sorted(types.items())),
        "event_shapes": [{"event_type": k[0], "part_type": k[1], "count": v}
                         for k, v in shapes.items()],
        "recognized_tool_event_count": len(timeline),
        "tool_event_counts": dict(sorted(tools.items())),
        "tool_events": timeline,
        "interpretation": "Observed events only; repeated records are not deduplicated calls. "
                          "Null status/error fields are unknown. No recognized event does not "
                          "prove no execution; inspect capture completeness and other schemas.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", help="saved JSONL file; use - for stdin")
    args = parser.parse_args()
    try:
        if args.capture == "-":
            result = summarize(sys.stdin)
        else:
            with Path(args.capture).open(encoding="utf-8") as stream:
                result = summarize(stream)
        json.dump(result, sys.stdout, indent=2)
        print()
    except (OSError, ValueError) as exc:
        parser.exit(2, f"ERROR: {exc}\n")


if __name__ == "__main__":
    main()
