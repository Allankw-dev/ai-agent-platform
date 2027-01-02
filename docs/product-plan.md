# Product plan: open, trusted, and able to earn

Status: **approved** (2026-12-14). Nothing here is built unless it says so. The build order below
comes before the one in `docs/MASTER_BUILD_INSTRUCTION.md`, whose engineering and security rules all
still apply. Each step gets its own pull request.

## Why

The product should be useful to any person or organization, stand apart from other agent builders,
be reliable, and earn income for its owner. The original brief lists features; it does not say why
someone would pick this product or how it pays for itself.

## The promise

**AI agents that ask before they act.**

| What people get | State today |
| --- | --- |
| Risky actions wait for a person to approve | Built |
| An approved action is never carried out twice, even after a crash | Built and tested |
| Hard limits on tokens and cost, also under simultaneous runs | Built and tested |
| One button stops everything | Built |
| A readable record of who approved what, and what happened | Recorded, but **no screen shows it** |
| Approve from a phone, where the request arrives | Not built |

## Approaches considered

| Way | Trade-off |
| --- | --- |
| Hosted only, private code | Simplest to charge for; hardest to earn trust; drops the open-source goal |
| **Open code (AGPL-3.0) with paid hosting (chosen)** | Anyone can inspect and self-host it; hosting earns; hosting must stay clearly easier |
| Apache-2.0 for everything | Widest reuse, but anyone may sell it without giving anything back |

The owner asked for whichever choice best brings users. Open code was chosen because it earns trust
and reach without an advertising budget. AGPL means a company offering a modified version as a
service must publish its changes or buy a commercial licence.

## Goals

- A new user finishes a useful run **within five minutes** of connecting an AI provider.
- No customer can cost more than the plan allows.
- The self-hosted edition is the full product, not a cut-down one.

## Not now

Marketplace, visual workflow editor, multi-agent teams, SDKs and the CLI. They return after launch,
in the order users ask for them.

## Never

Agents moving money by themselves; invented users, reviews or numbers; selling customer data;
weakening approvals to make a demo look faster.

## Build order

Public beta comes **before** billing: people have to find it useful before a price means anything.

1. **Finish 6D.** Approval notifications (ids and names only), the separate-approver setting, and
   retries for read-only tools. **Built.**
2. **Own AI provider.** Organizations connect their own AI account, with the provider they choose.
   Design and steps in `docs/ai-connections-design.md`: A (Gemini) and B (OpenRouter,
   Groq, Mistral, DeepSeek and others by address) are built. There is no free trial for now.
3. **First five minutes.** A starter gallery, guided setup, and an Activity screen showing the
   record of actions and approvals. Templates use only tools that exist: for example a daily Slack
   summary, an API or website check that reports to Slack, and a reply drafter. Approval pages must
   work well on a phone.
4. **Open release and public beta.** Domain, licence files, contribution agreement,
   self-hosting guide, production deployment, a load test with fake AI replies (and fixes for what
   it shows to be slow), backup and restore test, privacy policy and terms,
   and a public page for each template so people can find it through search.
5. **Plans and billing** (below).
6. **What users ask for next.** Likely evaluations (6E), monitoring (6F), conversations (6G), more
   providers (6H), Gmail, GitHub and WhatsApp tools, then documents and workflows.

## Plans

Amounts are decided during the beta, from measured cost per run.

| | Free | Pro | Team | Self-hosted |
| --- | --- | --- | --- | --- |
| For | One person trying it | One person relying on it | A company | Anyone who runs servers |
| AI use | Own key | Included up to a hard cap, or own key | Same, larger | Own key |
| Schedules and webhooks | Limited | Yes | Yes | Yes |
| Members | 1 | A few | Many | Unlimited |
| History kept | Short | Longer | Longest | Their choice |

Approvals, limits, the emergency stop and tenant isolation are in **every** plan. Safety is the
product, so it is never an upgrade.

### Billing rules

- The plan sets a ceiling. Today an owner can raise their own quota freely under Usage; with
  billing they can lower it, but not exceed the plan.
- At the cap, new runs are refused with a clear message. There are no surprise charges.
- Cards renew automatically. M-Pesa customers pay for a period or top up credit, because Paystack
  does not support automatic M-Pesa renewal.
- Only a verified payment-provider event changes a plan, and each event counts once.
- A failed payment gives a grace period, then Free limits. Data is not deleted for non-payment.
- Self-hosted installations have billing switched off.

## How people find it

1. The public repository: a clear README, a short real recording, and one command to run it.
2. A public page per template, answering what people search for.
3. Launch posts where builders are (Hacker News, Product Hunt, Reddit, developer groups), sent by
   the owner.
4. Articles on the hard problems already solved, such as never running an approved action twice.

Measure sign-ups, first successful run, and organizations still running agents after four weeks.
The last one decides whether to spend more on reach.

## Risks

- **Google's terms for free Gemini quota.** Archived versions say free-tier content may be read by
  people and used to improve products, and that the free tier may not serve users in the EEA, UK or
  Switzerland. Check the current terms; the hosted service should use a billing-enabled key.
- **Self-hosted sign-in** runs Supabase's own open-source auth server, so no hosted account is needed.
  Tested from install to restore on every pull request (`docs/self-hosting.md`). Its version is pinned:
  raise it on purpose, and run that test.
- **No free trial** means a new user needs an AI key before the first run. Google AI Studio gives one
  without a card; watch in the beta whether people stop at that step.
- **Support load** from self-hosters. Community support by default; paid support is separate.
- **Payments outside Africa.** Whether a merchant-of-record service accepts the owner's country is
  unconfirmed.
- **Commercial licences** need a lawyer, a dependency licence check, and a contribution agreement.
- Income is not guaranteed. The beta exists to find out cheaply.

## Left for the owner

Final prices, who signs legal documents, and when to announce. The name is **Ackgate** (chosen
2026-12-14). Still to do before announcing it: a trademark search, and buying a domain.
