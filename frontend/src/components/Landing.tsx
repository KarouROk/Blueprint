'use client';

import Link from 'next/link';
import { useEffect, useState, type FormEvent } from 'react';
import { Brand } from '@/components/Brand';
import { HeroSheet } from '@/components/HeroSheet';
import { ThemeToggle } from '@/components/ThemeToggle';
import { api } from '@/lib/api';
import { loadConfig } from '@/lib/session';

const steps = [
  {
    title: 'Describe the workflow',
    body: 'Draw states and transitions on the canvas, start from a template, or describe the process in plain language and let the assistant draft it.',
  },
  {
    title: 'Let the engine check it',
    body: 'Unknown references, ambiguous transitions, unreachable states and dead ends are flagged with a fix for each. A language model never decides what is correct.',
  },
  {
    title: 'Simulate it with real data',
    body: 'Replay events, watch guards allow or block each step, and get scenarios that cover every transition, ready to become tests.',
  },
  {
    title: 'Hand it to your agents',
    body: 'Coding agents read the verified specification over MCP and test their code against the scenarios. A pull-request check keeps it valid.',
  },
];

// Real messages from the validator, for a draft with four deliberate mistakes.
const caught = [
  { code: 'UNKNOWN_ACTOR', where: 'transitions[3].actor', text: "Transition 'resume' names unknown actor 'customr'." },
  {
    code: 'AMBIGUOUS_TRANSITIONS',
    where: 'transitions[2]',
    text: "In state 'active', event 'cancel' can fire several transitions: 'cancel_now', 'cancel_at_period_end'.",
  },
  {
    code: 'INVALID_EXPRESSION',
    where: 'transitions[0].guard',
    text: "Guard of transition 'convert' is invalid: ordering comparisons need numbers, got number and string.",
  },
  { code: 'UNREACHABLE_STATE', where: 'states[2]', text: "State 'paused' can never be reached from the initial state." },
];

const plans = [
  {
    name: 'Local',
    price: 'Free',
    unit: 'for individuals and evaluation',
    features: ['Visual editor, CLI and MCP server', 'Validation, simulation and test scenarios', 'Assistant with your own model, local or hosted', 'Non-commercial licence'],
    cta: { label: 'Open the editor', href: '/app/' },
  },
  {
    name: 'Team',
    price: 'CHF 29',
    unit: 'per user per month',
    features: ['Hosted workspaces for your team', 'Every save kept as a version', 'Assistant included, no keys to manage', 'GitHub pull-request checks', 'Commercial use'],
    cta: { label: 'Join the waitlist', href: '#waitlist' },
    featured: true,
  },
  {
    name: 'Enterprise',
    price: 'Custom',
    unit: 'annual agreement',
    features: ['Single sign-on and audit log', 'Self-hosted licence', 'Support with a response time', 'Help modelling your first workflows'],
    cta: { label: 'Talk to us', href: '#waitlist' },
  },
];

export function Landing() {
  // Once this server takes payments, the Team plan starts with signing in.
  const [billing, setBilling] = useState(false);
  useEffect(() => {
    let cancelled = false;
    void loadConfig().then((config) => !cancelled && setBilling(config.billing));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="landing">
      <header className="app-header landing-header">
        <Brand href="/" />
        <nav className="app-nav" aria-label="Sections">
          <a href="#how">How it works</a>
          <a href="#agents">For agents</a>
          <a href="#pricing">Pricing</a>
        </nav>
        <div className="toolbar-spacer" />
        <ThemeToggle />
        <Link href="/app/" className="button is-primary">
          Open the editor
        </Link>
      </header>

      <main>
        <section className="hero">
          <div className="hero-copy">
            <h1>Give your coding agents a workflow they can’t misread.</h1>
            <p className="lede">
              Blueprint turns business rules into a checked specification: states, transitions, guards and invariants. A deterministic engine
              validates and simulates it, writes the test scenarios, and serves it to AI agents over MCP.
            </p>
            <div className="hero-actions">
              <Link href="/app/" className="button is-primary is-large">
                Open the editor
              </Link>
              <a href="#waitlist" className="button is-large">
                Get early access for teams
              </a>
            </div>
            <p className="hero-note">Runs locally for free. Hosted team workspaces are on the way.</p>
          </div>
          <HeroSheet />
        </section>

        <section id="how" className="band">
          <h2>From a rule in someone’s head to code an agent can verify</h2>
          <ol className="steps">
            {steps.map((step) => (
              <li key={step.title}>
                <h3>{step.title}</h3>
                <p>{step.body}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="band split">
          <div>
            <h2>Mistakes it catches before they become code</h2>
            <p className="muted">
              Every problem has a stable code, a path into the document and a hint. The same checks run in the editor, the CLI, the API and for
              agents, so a rule is never implemented twice.
            </p>
          </div>
          <ul className="caught">
            {caught.map((issue) => (
              <li key={issue.code}>
                <code>{issue.code}</code>
                <span>{issue.text}</span>
                <small>{issue.where}</small>
              </li>
            ))}
          </ul>
        </section>

        <section id="agents" className="band split">
          <div>
            <h2>Built for Claude Code, Cursor and every MCP client</h2>
            <p className="muted">
              Agents list, read, validate and simulate specifications, and Blueprint refuses to save one that has errors. The{' '}
              <code>implement_workflow</code> prompt asks an agent to build the workflow and test it with the generated scenarios.
            </p>
            <ul className="tool-list">
              {['list_specs', 'get_spec', 'validate_spec', 'save_spec', 'allowed_events', 'simulate', 'generate_test_scenarios', 'export_mermaid'].map(
                (tool) => (
                  <li key={tool}>
                    <code>{tool}</code>
                  </li>
                ),
              )}
            </ul>
          </div>
          <pre className="code-sample">
            <code>{`{
  "mcpServers": {
    "blueprint": {
      "command": "uv",
      "args": ["run", "blueprint", "mcp",
               "--workspace", "specs"]
    }
  }
}`}</code>
          </pre>
        </section>

        <section id="pricing" className="band">
          <h2>Pricing</h2>
          <div className="plans">
            {plans.map((plan) => (
              <div key={plan.name} className={`plan${plan.featured ? ' is-featured' : ''}`}>
                <h3>{plan.name}</h3>
                <p className="plan-price">
                  <strong>{plan.price}</strong> <span>{plan.unit}</span>
                </p>
                <ul>
                  {plan.features.map((feature) => (
                    <li key={feature}>{feature}</li>
                  ))}
                </ul>
                {billing && plan.name === 'Team' ? (
                  <a href="/app/team/" className="button is-primary">
                    Start with Team
                  </a>
                ) : (
                  <a href={plan.cta.href} className={`button${plan.featured ? ' is-primary' : ''}`}>
                    {plan.cta.label}
                  </a>
                )}
              </div>
            ))}
          </div>
        </section>

        <section id="waitlist" className="band waitlist">
          <div>
            <h2>Get early access for your team</h2>
            <p className="muted">
              We are working with a small group of teams that build with coding agents. Tell us which workflow you would model first and we will
              invite you to a 30-minute call and the hosted beta.
            </p>
          </div>
          <WaitlistForm />
        </section>
      </main>

      <footer className="landing-footer">
        <Brand href="/" />
        <a href="https://github.com/KarouROk/Blueprint">Source on GitHub</a>
        <a href="https://github.com/KarouROk/Blueprint/blob/main/LICENSE">PolyForm Noncommercial licence</a>
      </footer>
    </div>
  );
}

function WaitlistForm() {
  const [state, setState] = useState<'idle' | 'sending' | 'done'>('idle');
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    setState('sending');
    setError(null);
    try {
      await api.joinWaitlist({
        email: data.email,
        company: data.company,
        role: data.role,
        use_case: data.use_case,
        website: data.website,
      });
      setState('done');
    } catch (reason) {
      setError((reason as Error).message);
      setState('idle');
    }
  };

  if (state === 'done') {
    return (
      <div className="waitlist-done" role="status">
        <h3>You’re on the list</h3>
        <p className="muted">We will write to you from a real person, usually within a few days.</p>
      </div>
    );
  }

  return (
    <form className="waitlist-form" onSubmit={(event) => void submit(event)}>
      <div className="field-pair">
        <div className="field">
          <label htmlFor="wl-email">Work email</label>
          <input id="wl-email" name="email" type="email" required autoComplete="email" />
        </div>
        <div className="field">
          <label htmlFor="wl-company">Company</label>
          <input id="wl-company" name="company" autoComplete="organization" maxLength={200} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="wl-role">Your role</label>
        <select id="wl-role" name="role" defaultValue="engineer">
          <option value="engineer">Engineer</option>
          <option value="engineering_lead">Engineering lead or CTO</option>
          <option value="product">Product</option>
          <option value="founder">Founder</option>
          <option value="other">Something else</option>
        </select>
      </div>
      <div className="field">
        <label htmlFor="wl-use">Which workflow would you model first?</label>
        <textarea id="wl-use" name="use_case" rows={3} maxLength={2000} placeholder="Refund approvals, KYC checks, order fulfilment…" />
      </div>
      {/* Hidden from people; bots that fill every field give themselves away. */}
      <div className="visually-hidden" aria-hidden="true">
        <label htmlFor="wl-website">Website</label>
        <input id="wl-website" name="website" tabIndex={-1} autoComplete="off" />
      </div>
      {error && <p className="notice is-error">{error}</p>}
      <button type="submit" className="is-primary is-large" disabled={state === 'sending'}>
        {state === 'sending' ? 'Joining…' : 'Join the waitlist'}
      </button>
    </form>
  );
}
