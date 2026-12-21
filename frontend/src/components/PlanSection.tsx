'use client';

import { useEffect, useState } from 'react';
import { useAccount } from '@/components/Account';
import { useFeedback } from '@/components/Feedback';
import { api } from '@/lib/api';
import { reloadAt } from '@/lib/session';
import type { Org } from '@/lib/types';

const FREE_LIMITS = 'Up to 3 workflows, one person, no assistant.';

function describe(org: Org): { title: string; body: string; warning?: string } {
  if (org.plan === 'enterprise') return { title: 'Enterprise plan', body: 'Your contract covers this organisation. Contact us to change it.' };
  if (org.plan === 'team') {
    const warning =
      org.subscription_status === 'past_due'
        ? 'The last payment failed. Update the card to keep the Team plan; Stripe retries for a few days.'
        : undefined;
    return { title: 'Team plan', body: 'Unlimited workflows and members, with the assistant. Billed per member each month.', warning };
  }
  const lapsed = org.subscription_status && org.subscription_status !== 'canceled' ? ` The subscription is ${org.subscription_status}.` : '';
  return { title: 'Free plan', body: FREE_LIMITS + lapsed };
}

/** The organisation's plan, with the way to upgrade or manage it on Stripe. */
export function PlanSection({ org }: { org: Org }) {
  const { config, reload } = useAccount();
  const { toast } = useFeedback();
  const [busy, setBusy] = useState(false);
  const admin = org.role === 'owner' || org.role === 'admin';

  // Coming back from Stripe Checkout. The webhook may land a moment after the
  // redirect, so the plan is fetched again shortly after.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const outcome = params.get('billing');
    if (!outcome) return;
    window.history.replaceState(null, '', window.location.pathname);
    if (outcome === 'success') {
      toast('Payment received. Welcome to the Team plan.');
      const timer = window.setTimeout(() => void reload(), 2500);
      return () => window.clearTimeout(timer);
    }
    toast('Checkout cancelled. Nothing was charged.');
  }, [reload, toast]);

  if (!config.billing) return null;
  const plan = describe(org);

  const go = async (action: 'checkout' | 'portal') => {
    setBusy(true);
    try {
      const { url } = action === 'checkout' ? await api.checkout(org.id) : await api.billingPortal(org.id);
      reloadAt(url);
    } catch (error) {
      toast((error as Error).message, { tone: 'error' });
      setBusy(false);
    }
  };

  return (
    <section className="settings-section plan-section">
      <h2>Plan</h2>
      <div className={`plan-card plan-${org.plan}`}>
        <div>
          <p className="plan-name">{plan.title}</p>
          <p className="muted">{plan.body}</p>
          {plan.warning && <p className="plan-warning">{plan.warning}</p>}
        </div>
        {admin && org.plan === 'free' && (
          <button type="button" className="is-primary" disabled={busy} onClick={() => void go('checkout')}>
            {busy ? 'Opening Stripe…' : 'Upgrade to Team'}
          </button>
        )}
        {admin && org.plan === 'team' && (
          <button type="button" disabled={busy} onClick={() => void go('portal')}>
            {busy ? 'Opening Stripe…' : 'Manage billing'}
          </button>
        )}
      </div>
      {!admin && org.plan === 'free' && <p className="muted">Ask an owner or admin of {org.name} to upgrade.</p>}
    </section>
  );
}
