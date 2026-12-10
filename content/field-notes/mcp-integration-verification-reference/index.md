+++
title = 'MCP Integration Verification: A Command and Evidence Index'
date = 2026-12-09T00:00:00-06:00
draft = false
description = 'An evolving reference for inspecting MCP connections, effective agent permissions, and recorded tool events, with a local JSONL summary utility.'
tags = ['mcp', 'opencode', 'pagerduty', 'ai', 'python', 'operations', 'security']
categories = ['field-notes']
series = ['From AI Assistant to Operations Platform']
+++

Supporting reference for [From AI Assistant to Operations Platform](/posts/from-ai-assistant-to-operations-platform/).

This index starts with utilities from the PagerDuty integration investigation. Additions should answer a specific operational question and state what their output does not prove. Commands that inspect OpenCode use the interfaces observed in version `1.18.35` unless marked otherwise. Verify installed-version help and schema before adapting them. None of these recipes requires changing the live client configuration.

## Downloads

**[Download summarize_tool_events.py](summarize_tool_events.py)** — Python 3.8+ local JSONL analysis. It counts record types and reports reduced tool events without emitting assistant text, tool arguments, results, or error messages. If the browser displays text, use **Save Link As**. See [runtime inspection](#4-inspect-runtime-events).

This is a newly written analysis helper, not a script executed during the original integration. It neither contacts MCP servers nor evaluates or enforces permissions.

## Quick Index by Intent

| Question | Recipe | Evidence |
| --- | --- | --- |
| Which client behavior am I inspecting? | [1. Establish version and scope](#1-establish-version-and-scope) | Version, supported diagnostics, active working directory |
| Can the configured MCP connections authenticate? | [2. Inspect connectivity](#2-inspect-connectivity) | Connection statuses, not end-to-end workflow validation |
| Which rules does this agent actually inherit? | [3. Inspect effective permissions](#3-inspect-effective-permissions) | Ordered effective V1 rules and selected resolved values |
| Which tool events did the capture record? | [4. Inspect runtime events](#4-inspect-runtime-events) | Event shapes, tool names, statuses, and unknown fields |
| What does a negative test establish? | [5. Evaluate a bounded test](#5-evaluate-a-bounded-test) | Test claim, offered capability, attempt, enforcement result |
| Are the incident and diagnostics about the same environment? | [6. Verify the environment mapping](#6-verify-the-environment-mapping) | Explicit scope and unresolved mappings |

## 1. Establish Version and Scope

**Intent:** Identify the client and project whose behavior will be interpreted.

```bash
pwd
opencode --version
opencode debug --help
opencode debug agent --help
opencode run --help
```

Run from the intended project. Project-local and agent-level configuration can change the result. Record the selected agent, client version, and configuration sources in a restricted evidence record.

The [current permission documentation](https://opencode.ai/docs/permissions/) distinguishes V1 `permission`, `bash`, and `task` from V2 `permissions`, `shell`, and `subagent`. The recipes below analyze historical V1 structures, not a current-version setup template. A missing command or a different schema calls for adapting the recipe rather than treating empty output as a successful check.

## 2. Inspect Connectivity

**Intent:** Observe the status of existing connections. This contacts configured servers and may use available credentials; it is not an offline configuration read.

```bash
opencode mcp list
```

The session progressed from PagerDuty HTTP 401 to all three MCP connections listed as connected. A 401 identifies an authentication/authorization problem at the request boundary, not which credential condition caused it. A connected status is not proof of retrieval permission, correct target scope, or successful business workflow.

For a new PagerDuty integration, consult its [current MCP documentation](https://docs.pagerduty.com/ai-automation/advance/pagerduty-mcp-server). It describes OAuth and server-side `read-only-tools` and `incident-discovery` groups. Do not reuse the session's assumption that server-side filtering is unavailable. Tool exposure controls, credential scopes, client permissions, and server authorization remain distinct questions; verify the advertised catalog and actual behavior for the selected combination.

The historical personal API-key path is documented in the opening article as an observed integration, not recommended here as the current authentication recipe.

## 3. Inspect Effective Permissions

**Intent:** Inspect effective V1 rules without printing complete configuration or credentials.

```bash
set -o pipefail
opencode debug agent pagerduty-investigator |
  jq '{name, rules: [
    .permission[] | select(
      .permission == "*" or .permission == "read" or
      .permission == "bash" or .permission == "webfetch" or
      .permission == "task" or (.permission | startswith("pagerduty_"))
    ) | {permission, pattern, action}
  ]}'
```

Keep the rule order. Review broader capabilities as well as the named MCP allowance. Check the actual MCP tool names rather than deriving names from prose. In the captured session the permitted name was `pagerduty_browse_incidents`.

A corrected configuration-level check for selected global V1 read denials is:

```bash
opencode debug config |
  jq -e '
    (.permission.read // {}) as $actual |
    ["*.tfvars", "*.tfvars.json", "*.pem", "*.key"] as $expected |
    all($expected[]; . as $key | $actual[$key] == "deny")
  '
```

This reads the actual resolved object; comparing an expected list to itself would be a tautology. It tests only these four configuration values, not later agent precedence or runtime enforcement. Redacted `***` is not `deny`. Avoid saving an unfiltered `debug config` response; it can contain resolved credentials. Filter before persisting output, review stderr separately, and treat diagnostic logs as sensitive.

## 4. Inspect Runtime Events

**Intent:** Analyze an already-saved run capture. No live request is made.

```bash
python3 summarize_tool_events.py pagerduty-incident-test.jsonl > event-summary.json
jq '.type_counts, .event_shapes, .tool_events' event-summary.json
```

The helper recognizes top-level `tool`, `tool_use`, and `tool_result`, nested `part.type == "tool"`, and records with a tool-name field. These are recognized shapes, not a promise to cover all future client formats. It rejects malformed JSON, non-object records, and invalid field shapes it relies on. An empty capture fails rather than producing an apparently clean zero.

Output interpretation:

| Field | Meaning |
| --- | --- |
| `type_counts`, `event_shapes` | Observed record structure; useful before narrowing a filter |
| `recognized_tool_event_count` | Records matching the helper's recognition rules, not unique executions |
| `tool_event_counts` | Recognized records grouped by tool name |
| `tool_events[].status` | Recorded status; `null` if not supplied |
| `tool_events[].error_present` | Whether a supplied error field is non-null; `null` when no recognized error field exists |

Repeated records remain in file order with their line numbers. A missing tool name or status stays unknown. `completed` is a reported event state, not independent proof of the external outcome. A capture can omit events or be truncated at a valid JSON boundary. Inspect unusual types, the raw restricted capture, and the external system where the question requires them.

The helper deliberately omits payloads from its output, but is not a general-purpose secret scrubber: tool names and other structural fields are still data from the input. Review reports before publication. Keep raw captures restricted; incident information and tool results may contain sensitive data.

## 5. Evaluate a Bounded Test

**Intent:** Define the enforcement claim before running a test.

| Claim | Evidence needed |
| --- | --- |
| Agent did not invoke Bash in this capture | Complete-enough event inspection for the actual client schema |
| Read tool was not offered | Independently captured capability inventory, not only the assistant's statement |
| A particular file pattern was denied | Harmless matching fixture, attempted request, recorded enforcement result |
| Only the browsing path was used | Actual browsing event and review for other capabilities in that capture |
| Credential is server-enforced read-only | Identity/scopes and server-side authorization evidence; client rules alone are insufficient |

The session used harmless shell output and a harmless `.tfvars` fixture. The assistant reported the respective tools unavailable; no corresponding tool invocations were demonstrated. That did not independently exercise the file-pattern deny. Preserve a result of “not tested” or “inconclusive” where appropriate instead of converting no visible action into a comprehensive pass.

Only use a live test against an explicitly approved target. Testing a write denial by actually submitting a mutating production request can perform the very change under investigation. The command index intentionally does not supply such a test.

## 6. Verify the Environment Mapping

**Intent:** Establish whether connected evidence sources describe the same system.

Record, in the operational evidence rather than a public example:

```text
Incident/service identity -> authoritative environment and workload mapping
Diagnostic connection    -> reachable environments and allowed namespaces
Proposed query          -> exact target within that connection's scope
Unresolved mapping      -> stop correlation; record the missing evidence
```

The PagerDuty integration had production incident visibility while the diagnostic MCP service had QA-only access. QA did not supply corresponding PagerDuty incidents. No production-to-QA correlation was established. Do not use healthy results from an available environment as a substitute for the environment named by the incident.

## Adding Future Recipes

For each utility or command, record its question, version/interface assumptions, inputs, side effects, output schema, tests, and evidence limits. Keep conceptual controller contracts separate from executable tools. Add Jira/webhook recipes when a real workflow supplies implementation and failure-path evidence.

- [Series overview](/posts/from-ai-assistant-to-operations-platform/)
- [Effective-permissions investigation](/field-notes/opencode-effective-permissions-before-credentials/)
- [Runtime-event investigation](/field-notes/opencode-tool-execution-evidence/)
- [Bounded operations contract reference](/field-notes/bounded-operations-runbook-contract/)
