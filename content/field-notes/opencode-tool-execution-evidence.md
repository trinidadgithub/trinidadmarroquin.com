+++
title = 'The Agent Returned an Answer. Which Tool Actually Ran?'
date = 2026-12-09T00:00:00-06:00
draft = false
description = 'A PagerDuty/OpenCode investigation showing why a plausible answer, an empty event filter, and a recorded completed tool call support different conclusions.'
tags = ['opencode', 'mcp', 'pagerduty', 'ai', 'observability', 'operations']
categories = ['field-notes']
series = ['From AI Assistant to Operations Platform']
+++

Companion field note for [From AI Assistant to Operations Platform](/posts/from-ai-assistant-to-operations-platform/).

The investigator returned a table of five PagerDuty incidents. The next useful question was not whether the table looked convincing. It was whether the response came through the one browsing tool I had allowed.

The first JSONL inspection returned no tool records. The tool had run; the filter was looking for a different event shape.

## Inspect the Schema Before Narrowing the Query

In the recorded OpenCode `1.18.35` session, this selection missed the call:

```jq
select(.type == "tool")
```

A structural summary exposed the actual records:

```bash
jq -r '[.type, (.part.type // "none")] | @tsv' \
  pagerduty-incident-test.jsonl | sort | uniq -c
```

The capture contained one top-level `tool_use` event whose nested part type was `tool`. Selecting that structure produced the relevant evidence:

```json
{
  "event_type": "tool_use",
  "part_type": "tool",
  "tool": "pagerduty_browse_incidents",
  "status": "completed",
  "error_present": false
}
```

The broader historical inspection was:

```bash
jq -c '
  select(.type == "tool" or .part.type == "tool" or .part.tool != null) |
  {event_type: .type, part_type: .part.type, tool: .part.tool,
   status: .part.state.status, error_present: (.part.state.error != null)}
' pagerduty-incident-test.jsonl
```

This is an example for the captured shape, not a universal OpenCode event schema. Preserve the original log and inspect unfamiliar event types before concluding that no tool ran. An expression that turns a missing error field into `false` also needs care: the supplied data and status determine what that field can establish.

## What the Successful Record Established

The incident table and completed browsing event supplied complementary observations:

- The assistant returned five incident rows.
- The supplied event summary showed a completed `pagerduty_browse_incidents` call.
- No management-tool call was observed in that capture.

The summary did not independently compare every answer field with the complete raw tool response or PagerDuty's audit record. Nor did it prove that the underlying personal API credential lacked write authority. The result was a demonstrated browsing path, not a universal read-only guarantee.

## Negative Tests Need Their Own Evidence Standard

Earlier harmless shell and file-read requests returned textual statements that the tools were unavailable. Those checks did not show successful tool invocations. They also did not show a resource-specific permission rejection.

| Observation | Supported interpretation |
| --- | --- |
| Assistant says a tool is unavailable | A textual report about the session; inspect capability/enforcement evidence before generalizing |
| Narrow filter returns no rows | No records matched that filter; schema mismatch remains possible |
| Capture contains no recognized tool event | No such event was observed; completeness and format still matter |
| Attempted call has an explicit permission rejection | Evidence of that request's enforcement result |
| Tool event reports completion | That event records completion; inspect result and target before claiming success at the system boundary |

A test that never attempts a file read cannot independently prove that a filename-specific deny rule rejected it. The [permissions field note](/field-notes/opencode-effective-permissions-before-credentials/) explains the configuration issue that led to that test.

## Preserve Observation Boundaries in the Utility

The [command reference](/field-notes/mcp-integration-verification-reference/#4-inspect-runtime-events) includes a downloadable local helper. It recognizes the event shapes demonstrated here and several closely related forms, counts event types, and emits a reduced tool-event timeline without copying tool inputs, results, or assistant text into its report.

It reports missing statuses and error fields as unknown, preserves repeated events, and labels its totals as event counts rather than execution counts. One call can produce several lifecycle records. Logs can also be truncated at a valid JSON boundary, which no parser can identify from syntax alone.

The utility is an inspection aid, not an enforcement engine or a verdict that an agent stayed within policy. Its job is to make the next question easier to answer: what does this capture actually show?

## References

- [Series overview](/posts/from-ai-assistant-to-operations-platform/)
- [PagerDuty Was Connected. Read-Only Still Needed Proof.](/posts/from-ai-assistant-to-operations-platform/pagerduty-connected-read-only-needed-proof/)
- [MCP integration verification reference and helper](/field-notes/mcp-integration-verification-reference/)
- [OpenCode CLI documentation](https://opencode.ai/docs/cli/) — verify supported flags and output behavior for the installed version.
