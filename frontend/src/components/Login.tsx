'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { Brand } from '@/components/Brand';
import { loadConfig, supabase } from '@/lib/session';

/** Where to go after signing in: only paths on this site, never another origin. */
function nextPath(): string {
  const next = new URLSearchParams(window.location.search).get('next') ?? '/app/';
  return next.startsWith('/') && !next.startsWith('//') ? next : '/app/';
}

export function Login() {
  const [state, setState] = useState<'checking' | 'ready' | 'sending' | 'sent' | 'local'>('checking');
  const [email, setEmail] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      const config = await loadConfig();
      if (config.mode === 'local') return setState('local');
      const client = await supabase();
      // Returning from a magic link or GitHub: the client reads the session from the URL.
      const { data } = (await client?.auth.getSession()) ?? { data: { session: null } };
      if (data.session) window.location.replace(nextPath());
      else setState('ready');
      client?.auth.onAuthStateChange((_event, session) => {
        if (session) window.location.replace(nextPath());
      });
    })();
  }, []);

  const redirectTo = () => `${window.location.origin}/app/login/?next=${encodeURIComponent(nextPath())}`;

  const sendLink = async (event: FormEvent) => {
    event.preventDefault();
    const client = await supabase();
    if (!client) return;
    setState('sending');
    setError(null);
    const { error } = await client.auth.signInWithOtp({ email, options: { emailRedirectTo: redirectTo() } });
    if (error) {
      setError(error.message);
      setState('ready');
    } else setState('sent');
  };

  const withGitHub = async () => {
    const client = await supabase();
    const result = await client?.auth.signInWithOAuth({ provider: 'github', options: { redirectTo: redirectTo() } });
    if (result?.error) setError(result.error.message);
  };

  return (
    <div className="login">
      <div className="login-card">
        <Brand href="/" />
        {state === 'local' ? (
          <>
            <h1>No sign-in needed</h1>
            <p className="muted">This Blueprint runs locally, without accounts.</p>
            <a className="button is-primary is-large" href="/app/">
              Open your workflows
            </a>
          </>
        ) : state === 'sent' ? (
          <>
            <h1>Check your email</h1>
            <p className="muted">
              We sent a sign-in link to <strong>{email}</strong>. Open it on this device to continue.
            </p>
            <button type="button" className="link" onClick={() => setState('ready')}>
              Use another address
            </button>
          </>
        ) : (
          <>
            <h1>Sign in to Blueprint</h1>
            <p className="muted">New here? Signing in creates your workspace.</p>
            <button type="button" className="is-large github" onClick={() => void withGitHub()} disabled={state === 'checking'}>
              <svg viewBox="0 0 16 16" aria-hidden="true">
                <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" />
              </svg>
              Continue with GitHub
            </button>
            <div className="login-or">or</div>
            <form onSubmit={(event) => void sendLink(event)}>
              <div className="field">
                <label htmlFor="login-email">Work email</label>
                <input
                  id="login-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </div>
              <button type="submit" className="is-primary is-large" disabled={state !== 'ready' || !email}>
                {state === 'sending' ? 'Sending…' : 'Email me a sign-in link'}
              </button>
            </form>
            {error && <p className="notice is-error">{error}</p>}
          </>
        )}
      </div>
    </div>
  );
}
