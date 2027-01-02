# What we say about Ackgate

Every page, post and email follows this. It holds only what is true today; a claim changes here first.

## Who it is for

**Small teams that want an AI agent to do routine work, but cannot let it act alone.** Today that means
teams that use Slack, or a service with a web API: a shop's or agency's back office, or the one
technical person in a small company.

Also: **people who build such agents** and want the approvals, limits and record ready made, on a
server of their own if they like.

## The problem

An agent that can send, post or change things will one day do the wrong one. So people either keep it
away from anything useful, or watch it all day.

## The promise

**AI agents that ask before they act.** The agent does the work, then waits. Nothing is sent, posted or
changed until a person lets it through.

## What makes it different

Other tools have approval steps too, so never say or hint that only Ackgate does. The difference is that
here **nobody has to remember to add one**:

| | Elsewhere | Ackgate |
| --- | --- | --- |
| n8n | A review step the builder adds and connects to chosen tools ([their guide](https://docs.n8n.io/advanced-ai/human-in-the-loop-tools)) | Always on for every tool that sends or changes something. It cannot be switched off. |
| Zapier Agents | A sentence in the agent's instructions ([their guide](https://help.zapier.com/hc/en-us/articles/41776074420493)) | Enforced by the platform, whatever the instructions or the model say. |

Read on 2 January 2027. Read both again before comparing in public, and never call another product unsafe.

## Three proof points

1. **What you approve is exactly what happens.** The person sees the final message or request, and that
   stored copy is what runs (`docs/approvals.md`).
2. **An approved action is never carried out twice, even after a crash.** We killed the worker, the
   database and the API while 60 simulated people used it for 9 minutes: no run was lost and no tool
   call ran twice. Earlier attempts lost three runs; each cause was fixed first (`docs/launch-testing.md`).
3. **You can check all of it.** The code is open (AGPL-3.0), and the whole product runs on your own
   server. Installing, losing and restoring one is tested on every change (`docs/self-hosting.md`).

## The one action

**Create an account and try the Reply drafter.** It needs no connection except an AI key, and it shows
a useful result first. For builders: **run it on your own computer** (`docs/self-hosting.md`).

Send people only to something that works that day: until the hosted service is open to everyone, the
second one is the only one to use.

## How we write

- Start with the reader's problem. Show the real product: a real screen or recording, never a mock-up.
- Plain words and short sentences. "Waits for you", not "human-in-the-loop orchestration".
- Say what it needs: an AI key of your own, and Slack or a web API for agents that act.
- Say that it is in beta, and free during it.

## Never

- Invented users, numbers, reviews, logos or awards, or a number nobody measured.
- "Safe", "secure" or "error-free" without saying what was tested. An agent can still write something
  wrong; the point is that a person sees it first.
- A tool, integration or price that does not exist yet.
- Asking friends for votes or comments, messages to people who did not ask for them, or the same text
  pasted in several places.
