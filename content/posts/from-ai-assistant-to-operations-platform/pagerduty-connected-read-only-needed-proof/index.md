+++
title = 'PagerDuty Was Connected. Read-Only Still Needed Proof.'
date = 2026-12-09T00:00:00-06:00
draft = false
description = 'Adding PagerDuty MCP to OpenCode exposed the difference between connectivity, credential authority, effective agent permissions, and recorded tool execution.'
tags = ['ai', 'automation', 'mcp', 'opencode', 'pagerduty', 'operations', 'security']
categories = ['posts']
series = ['From AI Assistant to Operations Platform']
+++

Part 1 of [From AI Assistant to Operations Platform](/posts/from-ai-assistant-to-operations-platform/).

I wanted PagerDuty incident context available in the same OpenCode environment that already connected to Atlassian and a QA Kubernetes diagnostic MCP service. The immediate objective was retrieval, not incident modification. The existing integrations needed to keep working.

Once PagerDuty appeared as connected, the transport problem was largely solved. The remaining operating question was: what had I actually authorized, and how would I know which capability the investigator used?

That question led through four separate observations: credential authority, client policy, effective agent permissions, and the runtime event record. None could substitute for the others.

## Start with a Narrow Observable Result

The initial inventory showed two connected integrations. I recorded the OpenCode version, inspected a filtered configuration summary, and preserved a restricted backup before adding project-local PagerDuty configuration. The recorded client was OpenCode `1.18.35`.

A first connection attempt returned HTTP 401. After supplying authentication, the connection list showed all three integrations connected. That established a successful connection path without losing the existing connection statuses. It did not retest every Atlassian or QA diagnostic operation.

The useful first outcome was one permitted incident-browsing call with inspectable results. Jira creation, incident acknowledgment, and Kubernetes operations were outside that milestone.

## A Retrieval Workflow Can Use a More Powerful Credential

The session used a personal API key under an account treated as having Responder authority. I did not establish a credential-level read-only restriction. Keeping a key out of the JSON configuration avoided embedding its value there; it did not reduce the permissions PagerDuty associated with the credential.

The implementation referenced an environment variable in the authorization header and supplied it for the connection test. Environment-based delivery still exposes a credential to the process using it and potentially its children. Clearing the parent shell variable afterward does not revoke a key or erase it from an already-running process.

Client-side tool restrictions addressed a different layer. The project denied PagerDuty tools broadly; a dedicated investigator later allowed only the incident-browsing tool. That constrained the intended interaction path, not the credential's authority outside that path.

| Layer | Evidence sought | What it does not establish |
| --- | --- | --- |
| Authentication | Successful authenticated connection | Least privilege |
| Credential authority | Identity permissions and scopes | Which tool ran in this session |
| Effective agent policy | Resolved rules and available capabilities | Runtime enforcement of every rule |
| Execution record | Actual tool name, status, and result | Complete absence of activity outside the capture |

## Inspect the Combined Policy

The global configuration already denied reads of sensitive file patterns. An agent-level broad `read` allowance appeared later in the resolved permission sequence. Under the client's ordered matching model, that later allowance could supersede the earlier specific denials.

Removing the broad agent allowance changed the effective sequence. The specific global denials remained visible. That was evidence about the combined configuration, not yet a runtime test of every sensitive path.

The investigation also contained a reassuring-looking merge check that compared a hard-coded list of expected keys with the same fixed list. It returned `true` regardless of the configuration it purported to inspect. The separately printed actual rule keys were useful; that boolean was not.

The [effective-permissions field note](/field-notes/opencode-effective-permissions-before-credentials/) develops both findings. Their common lesson is that a check needs to observe the thing named in its conclusion.

## An Answer Is Not an Execution Record

The investigator returned a table containing five incidents. That was useful output, but I wanted evidence that it came through the intended tool.

The initial event filter selected records whose top-level type was `tool`. It found none. Inspecting the captured event types revealed the actual shape: the tool event used top-level `tool_use`, with nested part type `tool`.

A broader inspection then showed:

```json
{
  "event_type": "tool_use",
  "part_type": "tool",
  "tool": "pagerduty_browse_incidents",
  "status": "completed",
  "error_present": false
}
```

That connected the returned answer to an observed completed browsing call. The supplied event summary contained one tool-use event, and no management-tool invocation was observed in that capture.

It did not establish an independent PagerDuty audit of all activity. It did establish more than the incident table alone, or an empty result from a filter written for a different event shape. The [execution-evidence field note](/field-notes/opencode-tool-execution-evidence/) explains the distinction and the negative tests that remained inconclusive.

## Connected Systems Still Need Matching Scope

The next proposed workflow was to combine a production incident with Kubernetes evidence. But the diagnostic MCP service had access only to QA clusters, and QA did not generate the corresponding PagerDuty incidents.

Three connected services did not constitute an end-to-end investigation of the same environment. A healthy QA query could not validate production health or explain a production incident. The combined workflow stopped at that boundary; cross-environment correlation remained unimplemented.

That scope distinction is an architectural input, not a missing permission to widen casually. A future controller needs an authoritative mapping from incident/service identity to the permitted environment and diagnostic target.

## Keep the Historical Path Separate from Current Setup Guidance

The captured session used a personal API-key header and reasoned about the tool-filtering options available to it. PagerDuty's current documentation describes OAuth setup and server-side `read-only-tools` and `incident-discovery` groups. It also documents excluding individual tools.

Those are important options for a new integration. Their documented existence means the historical assertion that the hosted service offers no server-side tool filtering should not be repeated as current guidance. No new test of those groups or current authentication behavior was performed in this investigation.

Likewise, OpenCode's current documentation distinguishes V2 `permissions` rules from the V1 `permission` syntax used here. A captured configuration is evidence for the tested client, not a timeless installation template. The [command reference](/field-notes/mcp-integration-verification-reference/) separates historical inspection commands from checks a new installation needs.

## The Platform Starts at the Authority Boundary

The demonstrated milestone was bounded: authenticated connectivity, an investigator configured for one browsing capability, and a captured completed incident-retrieval call. Some negative tests showed no observed tool use, but did not prove every denial mechanism. No Jira issue creation or production Kubernetes correlation was demonstrated.

The longer-term direction is a controller that owns event processing, durable state, approvals, retries, and execution evidence. An incident acknowledgment could trigger preparation of a Jira draft; it would not automatically authorize remediation. Those are design goals for later installments, not achievements to attribute to a connected MCP client.

The practical starting point is already useful: identify the authority at each layer and require the right evidence before describing what the assistant can do.

## References and Companion Material

- [Series overview and roadmap](/posts/from-ai-assistant-to-operations-platform/)
- [Effective permissions field note](/field-notes/opencode-effective-permissions-before-credentials/)
- [Tool execution evidence field note](/field-notes/opencode-tool-execution-evidence/)
- [MCP integration command and evidence index](/field-notes/mcp-integration-verification-reference/)
- [Bounded operations contract reference](/field-notes/bounded-operations-runbook-contract/)
- [PagerDuty MCP documentation](https://docs.pagerduty.com/ai-automation/advance/pagerduty-mcp-server)
- [OpenCode permissions documentation](https://opencode.ai/docs/permissions/)
