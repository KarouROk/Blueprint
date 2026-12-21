'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { AccountMenu, useAccount } from '@/components/Account';
import { Brand } from '@/components/Brand';
import { PlanSection } from '@/components/PlanSection';
import { useFeedback } from '@/components/Feedback';
import { ThemeToggle } from '@/components/ThemeToggle';
import { api } from '@/lib/api';
import { relativeTime } from '@/lib/format';
import { chooseOrg, reloadAt } from '@/lib/session';
import type { Team } from '@/lib/types';

export function AppShell({ children, current }: { children: ReactNode; current?: 'workflows' | 'team' }) {
  return (
    <div className="page">
      <header className="app-header">
        <Brand />
        <nav className="app-nav" aria-label="Main">
          <Link href="/app/" aria-current={current === 'workflows' ? 'page' : undefined}>
            Workflows
          </Link>
        </nav>
        <div className="toolbar-spacer" />
        <AccountMenu />
        <ThemeToggle />
      </header>
      {children}
    </div>
  );
}

export function TeamPage() {
  const { me, org } = useAccount();
  const { toast, confirm } = useFeedback();
  const [team, setTeam] = useState<Team | null>(null);
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<'member' | 'admin'>('member');
  const [teamName, setTeamName] = useState('');

  const refresh = useCallback(async () => {
    if (org) setTeam(await api.team(org.id));
  }, [org]);

  useEffect(() => {
    if (!org) return;
    let cancelled = false;
    api
      .team(org.id)
      .then((loaded) => !cancelled && setTeam(loaded))
      .catch((error: Error) => toast(error.message, { tone: 'error' }));
    return () => {
      cancelled = true;
    };
  }, [org, toast]);

  if (!me || !org) {
    return (
      <AppShell current="team">
        <main className="dashboard narrow">
          <h1>Team</h1>
          <p className="muted">
            Teams, invitations and billing are part of the hosted version. This Blueprint runs locally, so everything in the workspace
            folder is shared with whoever can open it.
          </p>
        </main>
      </AppShell>
    );
  }

  const admin = org.role === 'owner' || org.role === 'admin';

  const invite = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const invitation = await api.invite(org.id, email, role);
      await navigator.clipboard?.writeText(invitation.url).catch(() => undefined);
      toast(`Invitation link for ${invitation.email} copied. Send it to them.`);
      setEmail('');
      await refresh();
    } catch (error) {
      toast((error as Error).message, { tone: 'error' });
    }
  };

  const createTeam = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const created = await api.createOrg(teamName.trim());
      chooseOrg(created.id);
      reloadAt('/app/team/');
    } catch (error) {
      toast((error as Error).message, { tone: 'error' });
    }
  };

  return (
    <AppShell current="team">
      <main className="dashboard narrow">
        <div className="dash-head">
          <div>
            <h1>{org.name}</h1>
            <p className="muted">
              {org.personal ? 'Your personal workspace. Only you can see it.' : `You are ${org.role === 'member' ? 'a member' : `an ${org.role}`} of this team.`}
            </p>
          </div>
        </div>

        <PlanSection org={org} />

        {org.personal ? (
          <section className="settings-section">
            <h2>Work with your team</h2>
            <p className="muted">Create a team to share workflows and invite colleagues. Your personal workspace stays private.</p>
            <form className="inline-form" onSubmit={(event) => void createTeam(event)}>
              <label className="visually-hidden" htmlFor="team-name">
                Team name
              </label>
              <input id="team-name" placeholder="Team name, e.g. Acme Payments" value={teamName} onChange={(e) => setTeamName(e.target.value)} required maxLength={120} />
              <button type="submit" className="is-primary" disabled={!teamName.trim()}>
                Create team
              </button>
            </form>
          </section>
        ) : (
          <>
            <section className="settings-section">
              <h2>Members</h2>
              <ul className="member-list">
                {team?.members.map((member) => (
                  <li key={member.user_id}>
                    <span className="avatar" aria-hidden="true">
                      {member.email.slice(0, 1).toUpperCase()}
                    </span>
                    <span className="member-email">
                      {member.email}
                      {member.user_id === me.id && <span className="muted"> (you)</span>}
                    </span>
                    <span className="member-role">{member.role}</span>
                    {admin && member.user_id !== me.id && (
                      <button
                        type="button"
                        className="is-quiet"
                        onClick={async () => {
                          const ok = await confirm({
                            title: `Remove ${member.email}?`,
                            body: `They lose access to ${org.name} and its workflows.`,
                            confirm: 'Remove member',
                            danger: true,
                          });
                          if (!ok) return;
                          await api.removeMember(org.id, member.user_id).catch((e: Error) => toast(e.message, { tone: 'error' }));
                          await refresh();
                        }}
                      >
                        Remove
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </section>

            {admin && (
              <section className="settings-section">
                <h2>Invite people</h2>
                <p className="muted">Each invitation is a one-time link that only works for the address you enter.</p>
                <form className="inline-form" onSubmit={(event) => void invite(event)}>
                  <label className="visually-hidden" htmlFor="invite-email">
                    Email
                  </label>
                  <input id="invite-email" type="email" placeholder="colleague@company.com" value={email} onChange={(e) => setEmail(e.target.value)} required />
                  <label className="visually-hidden" htmlFor="invite-role">
                    Role
                  </label>
                  <select id="invite-role" value={role} onChange={(e) => setRole(e.target.value as 'member' | 'admin')}>
                    <option value="member">Member</option>
                    <option value="admin">Admin</option>
                  </select>
                  <button type="submit" className="is-primary">
                    Create invitation
                  </button>
                </form>
                {team && team.invitations.length > 0 && (
                  <ul className="member-list pending">
                    {team.invitations.map((invitation) => (
                      <li key={invitation.token}>
                        <span className="avatar is-pending" aria-hidden="true" />
                        <span className="member-email">
                          {invitation.email}
                          <span className="muted"> invited {relativeTime(invitation.created_at)}</span>
                        </span>
                        <span className="member-role">{invitation.role}</span>
                        <button
                          type="button"
                          className="is-quiet"
                          onClick={() =>
                            void navigator.clipboard
                              ?.writeText(invitation.url)
                              .then(() => toast('Invitation link copied.'))
                              .catch(() => toast(invitation.url))
                          }
                        >
                          Copy link
                        </button>
                        <button
                          type="button"
                          className="is-quiet"
                          onClick={async () => {
                            await api.revokeInvitation(org.id, invitation.token);
                            await refresh();
                          }}
                        >
                          Revoke
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )}
          </>
        )}
      </main>
    </AppShell>
  );
}
