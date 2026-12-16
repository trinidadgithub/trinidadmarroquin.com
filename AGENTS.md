# Agent instructions for trinidadmarroquin.com

This is a Hugo/PaperMod personal site. Work autonomously within the user's requested scope: inspect files, research public documentation, edit content or site code, run local checks, and make routine implementation decisions without asking permission at every step. Ask only when a material choice, missing fact, or high-risk action cannot be resolved safely from the request and evidence.

## Repository workflow

- Read relevant existing content and check `git status` before editing. Treat pre-existing changes and untracked files as user work; do not overwrite or discard them.
- Keep changes narrow and consistent with the surrounding Markdown, TOML, templates, and tests. Avoid modifying the PaperMod submodule unless the task specifically requires it.
- Field notes live in `content/field-notes/`; posts live in `content/posts/`. Use the existing TOML front matter and linking conventions. **Set `draft = false` on new content by default** so it appears on the user's normal local Hugo server. Set it true only if the user explicitly requests a hidden draft.
- For field notes, lead with the operational symptom and what was observed. Use concrete, safe examples where useful. Distinguish verified results, operator reports, inferences, and remaining unknowns; do not turn a canary into a fleet-wide claim or a proposed fix into a completed one.
- Anonymize private hostnames, addresses, account names, tokens, credentials, internal URLs, identifiers, and sensitive log content before putting evidence in public site content. Do not copy raw secrets, private exports, or unredacted infrastructure output into the repository. Cite public references for general mechanisms and describe the limits of private evidence.
- Build locally with `hugo --destination /tmp/opencode/<task-name>` (add `--buildDrafts` only when needed); avoid writing generated output into tracked paths. Run relevant tests for code changes, such as `python3 -m unittest discover -s tests`, and check links, front matter, sensitive strings, and `git diff --check`. Existing theme warnings are not grounds for unrelated edits.

## Permissions and stop conditions

- Without additional prompting, you may read local files and Git history, use read-only web or repository searches, edit files relevant to the requested task, run local builds and tests, and inspect the resulting diff. Prefer read-only inspection of any external system.
- For work the user has asked to **deliver for merge**, you may create a topic branch, commit only your scoped changes, and push that branch to `origin` without seeking separate approval for each Git command. Do not create a PR, merge, deploy, publish externally, or push directly to `main` unless requested. For an exploratory review or a locally requested draft, leave changes uncommitted and unpushed unless asked otherwise.
- Never reset, clean, force-push, delete branches, discard someone else's work, or rewrite shared history on your own initiative. Fetching and comparing with `origin/main` is fine; do not silently update or replace the user's working branch.
- This document does **not** authorize changing live clusters, cloud resources, DNS, vCenter, GitOps applications, credentials, or external accounts. Read-only diagnostics must respect available access and the task's scope. Obtain explicit task-level authorization before any live mutation or destructive operation.
- If evidence conflicts, a proposed step risks data loss, or the target of a destructive action is unclear, stop and ask a focused question. Otherwise complete the safe work, report the outcome and validation, and call out any unresolved limits.
