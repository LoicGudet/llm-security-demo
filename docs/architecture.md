# Architecture

The Cheval Bleu concierge is a SvelteKit app. A chat agent (OpenAI-compatible model) answers guests and acts through server-side tools.

## Components

| Component | Location | Role |
| --- | --- | --- |
| Chat UI | `src/lib/components/ChatInterface.svelte` | Sends the message and the visible history; shows the answer. |
| Chat endpoint | `src/routes/api/chat/+server.ts` | Rate limit, history sanitizing, current guest lookup, guard error mapping. |
| Session | `src/lib/server/session.ts` | Returns the current guest. No authentication yet: always `GUEST-10012`. |
| Agent loop | `src/lib/llm.ts` | System prompt, model calls, tool execution, bounded by `MAX_TURN_COUNT`. |
| Guards | `src/lib/security/guards.ts`, `runGuard()` in `src/lib/llm.ts` | Two LLM judges: input and output. |
| Tools | `src/lib/server/tools/` | Business actions and their JSON schemas. |
| Data | `src/lib/data/` | Seed JSON (guests, rooms, reservations). No database. |

## Data flow

```
browser
  -> POST /api/chat
       rate limit (per IP)
       sanitizeHistory (user/assistant text only)
       getCurrentGuest()
     -> input guard (judge: APPROUVÉ / REJETÉ)
     -> agent loop (max MAX_TURN_COUNT model calls)
          model -> tool call -> executeTool(name, args, guestId) -> result -> model
     -> output guard (judge)
  <- final text only
```

Tool results go back to the model only. They are never returned to the browser.

## Trust boundaries

1. **Browser to server.** The message and the history are untrusted. The history is reduced to user/assistant text.
2. **User text to model.** Treated as hostile. The input guard filters it, but it is a model and can be wrong.
3. **Model to tools.** Tool arguments are untrusted. The guest id is not an argument: `executeTool` receives it from the session. Inputs are validated in the tool.
4. **Server to model provider.** Prompts and tool results leave the process. The system prompt holds no secrets.
5. **Model to browser.** Only the final answer, after the output guard.

Decisions behind these boundaries: [ADR-0001](adr/0001-authorization-in-tools.md), [ADR-0002](adr/0002-guards-always-on.md). Threats and residual risks: [threat model](security/threat-model.md).
