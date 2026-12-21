# Customer interviews

The landing page collects sign-ups; this guide turns them into conversations
that tell you whether teams will pay for Blueprint, and for what. Aim for 15 to
20 interviews before building anything big that the current product does not
already do.

## Who to talk to

Run `blueprint waitlist --csv > waitlist.csv` to export sign-ups. Prioritise:

1. **Engineering leads and CTOs** at teams of 5 to 50 engineers who already use
   coding agents (Claude Code, Cursor, Copilot agents) in daily work. They feel
   the pain and hold the budget.
2. **Teams with regulated or money-moving workflows**: payments, refunds,
   lending, insurance claims, KYC, healthcare scheduling. A wrong transition
   there costs real money, so a checked specification is worth paying for.
3. **Agencies and consultancies** that build similar workflows for many clients.

Outside the waitlist: your own network, Swiss tech meetups (Geneva, Lausanne,
Zurich), the Fongit and Genilem communities, and people who post about agents
getting business logic wrong.

## Before the call

- Read their sign-up note ("which workflow would you model first?").
- Ask for 30 minutes on video. Say plainly that you are learning, not selling.
- Have the hosted demo or `blueprint serve` ready, but do not open it until the
  last part of the call.

## The script (30 minutes)

Ask about the past, not hypotheticals. "Tell me about the last time…" beats
"Would you use…". Listen; write down their exact words.

**Their world (5 min)**

- What do you build, and how big is the team?
- How do coding agents fit into your work today? What do you let them do alone?

**The problem (15 min)**

- Tell me about the last time an agent, or a new engineer, got a business rule
  wrong. What happened? How did you find out? What did it cost?
- Where do your business rules live today: tickets, docs, code comments,
  someone's head?
- When a rule changes (say the refund window goes from 30 to 14 days), walk me
  through what happens until it is live.
- What have you tried to fix this? Specs in Markdown? State-machine libraries?
  Tests? Why did it stick, or not?
- If you could wave a wand, what would be different?

**The product (8 min)**

- Show one workflow close to theirs (start from a template). Let them drive.
- What would you need to see before your team relied on this?
- Who else would have to agree to start using it? Who pays for tools like this?

**Close (2 min)**

- What would make this a must-have rather than a nice-to-have?
- Can I follow up when the hosted version is ready? Would you introduce me to
  someone else who has this problem?

## What to listen for

| Signal | Strong | Weak |
| --- | --- | --- |
| Pain | Can name a recent incident and its cost | "It would be nice to…" |
| Current spend | Already pays for workarounds (time, tools, reviews) | Nothing tried yet |
| Urgency | Rolling out agents this quarter | "Someday" |
| Buyer | The person on the call controls budget or knows who does | No idea who would pay |
| Pull | Asks when they can use it, or to pay for early access | Polite interest only |

The strongest signal is a commitment: a pilot, a paid pre-order, an
introduction or time with their team. Praise is not a signal.

## Tracking

Keep one row per interview in a spreadsheet:

| Date | Company | Role | Team size | Agents used | Workflow | Pain (1-5) | Paying today for | Quote | Next step |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

After every five interviews, reread the quotes and update three things: who
the customer is, the problem in their words, and the price they reacted to.
Feed what you learn into [the roadmap](roadmap.md).
