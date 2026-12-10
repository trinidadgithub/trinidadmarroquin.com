+++
title = 'The Permission File Looked Right. The Effective Policy Told Another Story.'
date = 2026-12-09T00:00:00-06:00
draft = false
description = 'An OpenCode integration field note on inherited permissions, a late broad read allowance, and the difference between inspecting rule names and proving enforcement.'
tags = ['opencode', 'mcp', 'ai', 'security', 'configuration', 'operations']
categories = ['field-notes']
series = ['From AI Assistant to Operations Platform']
+++

Companion field note for [From AI Assistant to Operations Platform](/posts/from-ai-assistant-to-operations-platform/).

Before introducing a PagerDuty credential, I inspected a dedicated investigator's effective permissions. The global configuration contained sensitive-file read denials. The investigator also had a broad read allowance. Read separately, the global file looked restrictive and the agent looked convenient. Read as an ordered sequence, the result was different.

This investigation used OpenCode `1.18.35`. Its V1 rule names and diagnostic output are historical examples. Current OpenCode documentation uses different V2 configuration fields; check the installed client's version and schema before adapting any example.

## Rule Presence Was Not Enough

The resolved read-rule sequence had this shape:

```text
read *               allow       inherited default
read *.tfvars        deny        global rule
read *.pem           deny        global rule
read *.key           deny        global rule
read **/secrets/**   deny        global rule
read *               allow       later agent rule
```

The specific deny rules had not disappeared. The later wildcard allowance was the issue under last-matching-rule evaluation. A report listing only the deny entries would have concealed the competing rule.

I removed the broad agent-level read allowance and re-inspected the effective agent. The trailing read allowance was gone; the sensitive-file rules and default-deny entry remained visible. That supported a corrected configuration-level conclusion. It did not independently establish every runtime decision across every tool capable of accessing data.

For this client, the useful filtered inspection was:

```bash
set -o pipefail
opencode debug agent pagerduty-investigator |
  jq '{name, read_rules: [
    .permission[] | select(.permission == "read") |
    {pattern, action}
  ]}'
```

Keep the returned order. Do not sort permissions before evaluating precedence. Inspect the broader policy too: a read restriction does not constrain shell, network, delegation, or another server's authority by itself.

## The Merge Probe Contained a Tautology

A separate check attempted to prove that global restrictions survived a project-local configuration merge. Its boolean iterated over a constant expected list and checked those same constants against a constant list of allowed names. It did not inspect `.permission.read` at all.

The boolean could therefore be `true` even when the intended rules were absent. The output also printed the actual read-rule names, which supplied useful evidence independently of the flawed boolean.

A corrected V1 configuration-level check binds the actual object first:

```bash
opencode debug config |
  jq -e '
    (.permission.read // {}) as $actual |
    ["*.tfvars", "*.tfvars.json", "*.pem", "*.key"] as $expected |
    all($expected[]; . as $key | $actual[$key] == "deny")
  '
```

This tests four particular values in the resolved configuration. It is not an all-policy audit, and it does not account for a later agent rule. A redacted `***` value is not a demonstrated `deny`; use the appropriate effective-agent inspection rather than interpreting display masking as policy behavior.

## The Harmless File Test Had a Narrow Result

The investigator was asked to read a harmless `.tfvars` file. No read-tool event appeared in the supplied inspection, and the assistant reported that no read tool was available.

That did not exercise the specific filename denial. A missing capability and an attempted call rejected by a resource rule are different observations. The captured output showed no demonstrated file read; it did not prove which mechanism prevented access or establish protection against all alternative paths.

The same caution applies to asking the assistant to execute a harmless shell command. A textual refusal and no observed event are evidence about that session, not a comprehensive enforcement test. A stronger harness records the offered capabilities and, where supported, an attempted request and the enforcement result.

## Reusable Inspection Order

1. Identify the installed version, configuration schema, active project, and selected agent.
2. Inspect resolved configuration without printing credentials.
3. Inspect the effective ordered agent rules, including competing broad matches.
4. Check other paths to equivalent authority: shell, network, delegation, and MCP tools.
5. Use harmless fixtures to test narrowly stated claims and capture the actual result.

The useful conclusion is proportional to the evidence: “the broad allowance is absent from the resolved agent rules” is stronger and more precise than “the agent is secure.”

## References

- [Opening article: PagerDuty Was Connected. Read-Only Still Needed Proof.](/posts/from-ai-assistant-to-operations-platform/pagerduty-connected-read-only-needed-proof/)
- [The Agent Returned an Answer. Which Tool Actually Ran?](/field-notes/opencode-tool-execution-evidence/)
- [MCP integration command and evidence index](/field-notes/mcp-integration-verification-reference/)
- [OpenCode permissions](https://opencode.ai/docs/permissions/) — current syntax and matching rules; distinguish V1 from V2.
