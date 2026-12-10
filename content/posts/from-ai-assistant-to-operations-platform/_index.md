+++
title = 'From AI Assistant to Operations Platform'
date = 2026-12-09T00:00:00-06:00
draft = false
description = 'An ongoing engineering series on verified investigation, explicit authority, durable workflows, and bounded operational execution.'
+++

Connecting tools gives an assistant capabilities. Building an operations platform requires explicit authority, durable workflow state, bounded execution, and verifiable outcomes.

This ongoing series starts with a PagerDuty MCP integration in an existing OpenCode environment. The first useful milestone was modest: authenticate, retrieve incident context through a narrowly permitted tool, and inspect the execution evidence. That work exposed permission-ordering issues, inconclusive tests, and assumptions about the scope of connected systems.

The direction is a platform for delegated engineering responsibilities: collect evidence, prepare a recommendation, and execute a defined operation only under the conditions its owner established. The initial integration exists. The durable workflow controller and operational execution service discussed here are design work, not deployed capabilities demonstrated by that integration.

## Articles

1. [PagerDuty Was Connected. Read-Only Still Needed Proof.](/posts/from-ai-assistant-to-operations-platform/pagerduty-connected-read-only-needed-proof/) — the opening investigation and the distinction between connectivity, credential authority, effective permissions, and actual tool execution.

## Field Notes from the Investigation

- [The Permission File Looked Right. The Effective Policy Told Another Story.](/field-notes/opencode-effective-permissions-before-credentials/) — configuration inheritance, a late broad allow, and a validation expression that did not test its claimed condition.
- [The Agent Returned an Answer. Which Tool Actually Ran?](/field-notes/opencode-tool-execution-evidence/) — JSONL event shapes, negative-test limitations, and evidence of the permitted incident-browsing call.

These notes isolate questions that recur at the terminal. The articles develop the operating model; the notes preserve specific findings.

## Supporting References

- [MCP Integration Verification: A Command and Evidence Index](/field-notes/mcp-integration-verification-reference/) — expandable recipes for version checks, effective permissions, connection status, and local runtime-log analysis.
- **[Download summarize_tool_events.py](/field-notes/mcp-integration-verification-reference/summarize_tool_events.py)** — a local JSONL inspection helper; [usage and interpretation](/field-notes/mcp-integration-verification-reference/#4-inspect-runtime-events).
- [Bounded Operations: A Runbook Contract Reference](/field-notes/bounded-operations-runbook-contract/) — a starting design checklist for target identity, authorization, preflight, uncertain outcomes, and postflight. It describes requirements for a future executor, not an implemented API.

The references are intended to grow as utilities are tested and additional operations are implemented. Each addition should identify its purpose, inputs, observed behavior, and limits. Historical examples remain labeled with their tested version rather than silently becoming instructions for a different release.

## Upcoming Engineering Questions

The next articles will follow implementation evidence as it becomes available:

- **An acknowledgment is a trigger, not an execution approval:** PagerDuty events, structured Jira drafts, bounded issue creation, and duplicate prevention.
- **An approved operation is more than an allowed tool:** purpose-built operations, precondition revalidation, and approval tied to an exact target and plan.
- **Delegating responsibilities without delegating unbounded authority:** recurring work, durable state, interruption recovery, and accountable outcomes.

The distinction throughout is between demonstrated behavior, a design decision, and an intended future capability. A connected tool is a starting point; it is not a completed operational workflow.
