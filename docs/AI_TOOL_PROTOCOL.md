# Ease Health AI tool and UI-action protocol

## Tools versus MCP

Ease Health uses model tool/function calling for application capabilities. The backend advertises a role-specific set of LangChain tools with `bind_tools`; a model can request one by name with structured arguments. The server checks the active role's `ToolRegistry`, applies identity/ownership and workflow validation, and invokes the corresponding server function.

This is not MCP. MCP is a separate interoperability protocol for connecting an AI host to external tool servers. Internal application functions do not need an MCP server. An MCP adapter can be added later behind the same server-side authorization and execution layer if external integrations become useful.

## Request lifecycle

1. The authenticated route selects the patient or doctor tool catalog.
2. The model receives only that role's tool schemas.
3. The model returns a native structured tool call. A compatibility adapter can normalize Qwen-style `<tool_call>` text for models that do not emit native calls.
4. The server rejects tool names not registered for the active role. Route-level checks enforce patient ownership, doctor assignment, source-text confirmation and exact clinical fields.
5. Read-only tools return data to the model. Draft tools return a server-created, versioned UI-action envelope.
6. The API returns assistant prose and `ui_actions` separately. The model never writes HTML or selects a form URL.
7. The browser renders only known action types using fixed local templates. User submission still goes through the existing authenticated endpoint and server-side validation.

## UI action envelope

Internal tool results use protocol version 1: `protocol_version`, `kind: ui_action`, and an `action` object with a known `type` and object `payload`.

Current action types:

- `appointment_confirmation`
- `prescription_confirmation`
- `condition_update_confirmation`
- `preferences_update_confirmation`

The API returns `{"reply":"...","reload":false,"ui_actions":[{"type":"...","payload":{}}]}`. The browser does not parse JSON embedded in assistant Markdown. Unknown versions, action types and malformed envelopes are rejected by the protocol decoder. The frontend also ignores unknown action types.

## Safety boundaries

- The model cannot provide arbitrary HTML, JavaScript, URLs or form actions.
- The model cannot execute a state-changing database operation merely by returning JSON. Draft forms require explicit user submission.
- Patient and doctor tool catalogs are separate; each role has a server-side allowlist.
- The server remains authoritative for identity, patient ownership, doctor assignment, appointment source validation and prescription-field validation.
- Tool calls are bounded by the existing agent-loop limit. Local LLM remains disabled until the model passes separate safety and accuracy evaluation.

## Next stage

The role registry and typed UI protocol are in place, but role-specific dispatch branches still perform workflow-specific checks and invocation. Keep those checks server-side when extracting a shared executor. Do not move authorization into model prompts or trust model-supplied patient/doctor IDs. A future declarative catalog can add read-only/draft/state-changing classifications, permissions, JSON schemas, idempotency and audit metadata.
