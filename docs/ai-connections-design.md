# Bring your own AI provider: design

Status: **approved** (2026-12-14). Step 2 of `docs/product-plan.md`, changed in two ways the owner
asked for: people choose their own AI provider, and there is no free trial for now. It replaces
section 6H of `docs/phase6-design.md`.

## Why

Today every run spends one Gemini key that belongs to whoever runs the platform. With open sign-up
that person pays for everyone. Instead, each organization connects its own AI account, with the
provider it already uses, and pays that provider directly.

## What people see

1. **Integrations > AI providers > Connect.** Choose a provider, paste a key, press **Test**. The test
   lists the models the key can use, which does not generate any text.
2. **In the agent form**, choose the connection, then a model from that list (or type a name).
   Different agents can use different providers.
3. With nothing connected, the form and dashboard say "Connect an AI provider to run agents" and
   link to the page. Starting a run is refused with the same message, before it is queued.

## Providers

| Provider | How the engine talks to it | Step |
|---|---|---|
| Google Gemini | Existing client, with the organization's key | A |
| OpenRouter (one key, many companies' models), Groq, Mistral, DeepSeek | One shared client for the Chat Completions format | B |
| Any other service using that format, by address | Same client, public https addresses only | B |
| OpenAI | Its own client for the Responses API | C |
| Anthropic | Its own client for the native Messages API | D |

Gemini's client has been in use since Phase 3, so it is not marked "new".

Why OpenAI and Anthropic get their own clients: OpenAI's documentation says its newest models support
tools only through the Responses API, and Anthropic says its OpenAI-compatible endpoint is meant for
testing, not production. Until C and D are built, OpenRouter already reaches both companies' models.

## Approaches considered

1. **Reuse integrations and the vault (chosen).** An AI connection is an integration of a new kind.
   Encryption, write-only keys, owner/admin permissions, audit entries, disable and delete already
   exist and are tested.
2. A separate table for AI keys. Cleaner naming, but a second copy of everything above, and secrets
   are the worst thing to have two implementations of.
3. Only OpenRouter. Least code, but it forces everyone through one company and its fees.

## Rules

- **A run never changes provider or key by itself.** If a connection is disabled, deleted or its key is
  refused, the run fails and says so. It never falls back to another key.
- The connection is part of the agent version, like the model, so versions, rollback and deployments
  stay exact. Its organization is checked when the version is saved and again at run time.
- **Keys:** only `services/credentials.py` decrypts. A key is sent only to its provider's address, never
  after a redirect, and is scrubbed from error text. Provider errors become our own safe messages.
- **Custom addresses** use the existing `netsafety` checks (public address, https, port 443). Without
  that, anyone could point the server at its own internal network. Local models such as Ollama are
  therefore only for self-hosters, through a server setting.
- **The platform's own key** (`GEMINI_API_KEY`) stays useful for development and self-hosting. A new
  setting decides whether organizations may use it: on by default in development, **off by default in
  production**.
- The provider limiter counts per connection, so one organization cannot use up another's calls.
- Conversation state a provider returns is sent back only to that provider, unchanged.
- The connect page tells people to check their provider's terms: free plans may use what is sent.

## Costs

Organization token limits work as today. Dollar amounts need a price per model, which the server only
has for models in `MODEL_PRICES`. For any other model the app says that the **cost is not known**; the
Usage page used to show $0. A cost budget for such a model is refused, as today. Letting an
organization enter its own prices can come later.

## Steps (one pull request each)

- **A. Connections, with Gemini. Built.** New integration kind, connection on the agent version (migration),
  Test and model list, the agent form, the platform-key setting, the "connect first" messages, "cost
  not known". Also fixes a known bug: a broken reply from Gemini ends the run as an internal error.
- **B. Shared client. Built.** OpenRouter, Groq, Mistral, DeepSeek and custom addresses. Not built: the
  server setting for local models. No provider here has had a real run with a real key yet, so the
  connect form says each is new. Gemini has: a real run through a connection worked on 2026-12-14.
- **C. OpenAI.**
- **D. Anthropic.**

A and B are enough for a public beta.

## Testing

Each client is tested against a faked provider for: a plain answer, one and several tool calls, a
tool error, a cut-off reply, a refusal, wrong key, rate limit, server error, a time-out, and a reply
that is not valid JSON. Tests also plant a key and fail if it appears in any response, log, run step,
audit entry or trace. **A provider is called "tested" only after one real run with a real key**, which
the owner does; until then the page marks it "new".

## Sources (read 2026-12-14)

- OpenAI, function calling and reasoning guides: developers.openai.com/api/docs/guides/function-calling
- Anthropic, OpenAI SDK compatibility: platform.claude.com/docs/en/api/openai-sdk
- Groq, OpenAI compatibility: console.groq.com/docs/openai
- OpenRouter, reasoning and tool calls: openrouter.ai/docs/guides/best-practices/reasoning-tokens
- DeepSeek: api-docs.deepseek.com. Mistral: docs.mistral.ai/api/endpoint/chat (its pages disagreed on
  the address for this format; `api.mistral.ai/v1/chat/completions` and `/v1/models` both answer a
  made-up key with 401, so that is the one used).
