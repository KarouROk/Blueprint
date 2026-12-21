'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { useFeedback } from '@/components/Feedback';
import { api } from '@/lib/api';
import { chooseOrg, currentOrg, loadConfig, reloadAt, signOut, supabase, type ClientConfig } from '@/lib/session';
import type { Me, Org } from '@/lib/types';

interface Account {
  config: ClientConfig;
  /** Null in local mode. */
  me: Me | null;
  org: Org | null;
  reload: () => Promise<void>;
}

const AccountContext = createContext<Account>({
  config: { mode: 'local', auth: null, billing: false },
  me: null,
  org: null,
  reload: async () => {},
});

export const useAccount = () => useContext(AccountContext);

/**
 * Wraps every /app page. Locally it renders straight away. In hosted mode it
 * sends signed-out visitors to the sign-in page, picks the organisation to work
 * in, and accepts an invitation link (?invite=...) once the person is signed in.
 */
export function AccountGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { toast } = useFeedback();
  const [account, setAccount] = useState<Account | null>(null);
  const isLogin = pathname.startsWith('/app/login');

  useEffect(() => {
    if (isLogin) return;
    let cancelled = false;
    const load = async (): Promise<void> => {
      const config = await loadConfig();
      if (config.mode === 'local') {
        if (!cancelled) setAccount({ config, me: null, org: null, reload: load });
        return;
      }
      const client = await supabase();
      const { data } = (await client?.auth.getSession()) ?? { data: { session: null } };
      if (!data.session) {
        const next = encodeURIComponent(window.location.pathname + window.location.search);
        reloadAt(`/app/login/?next=${next}`);
        return;
      }
      const params = new URLSearchParams(window.location.search);
      const invite = params.get('invite');
      if (invite) {
        try {
          const joined = await api.acceptInvitation(invite);
          chooseOrg(joined.id);
          toast(`You joined ${joined.name}.`);
        } catch (error) {
          toast((error as Error).message, { tone: 'error' });
        }
        params.delete('invite');
        const query = params.toString();
        window.history.replaceState(null, '', window.location.pathname + (query ? `?${query}` : ''));
      }
      const me = await api.me();
      const org = me.orgs.find((o) => o.id === currentOrg()) ?? me.orgs[0];
      chooseOrg(org.id);
      if (!cancelled) setAccount({ config, me, org, reload: load });
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [isLogin, toast]);

  if (isLogin) return <>{children}</>;
  if (!account) return <div className="gate-loading" aria-busy="true" />;
  return <AccountContext.Provider value={account}>{children}</AccountContext.Provider>;
}

/** Organisation switcher and account actions for the header; nothing in local mode. */
export function AccountMenu() {
  const { me, org } = useAccount();
  if (!me || !org) return null;
  return (
    <div className="account-menu">
      <label>
        <span className="visually-hidden">Organisation</span>
        <select
          value={org.id}
          onChange={(event) => {
            chooseOrg(event.target.value);
            // Workflows belong to one organisation, so the editor goes back to the list.
            reloadAt(window.location.pathname.startsWith('/app/team') ? '/app/team/' : '/app/');
          }}
        >
          {me.orgs.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
              {o.plan !== 'free' ? ` (${o.plan})` : ''}
            </option>
          ))}
        </select>
      </label>
      <Link href="/app/team/" className="account-link">
        Team
      </Link>
      <button type="button" className="is-quiet" onClick={() => void signOut()} title={me.email}>
        Sign out
      </button>
    </div>
  );
}
