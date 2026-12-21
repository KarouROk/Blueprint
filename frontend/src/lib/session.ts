// Who is signed in, and in which organisation, when Blueprint runs in hosted mode.
// Locally there are no accounts and every function here is a no-op.
import type { SupabaseClient } from '@supabase/supabase-js';

export interface ClientConfig {
  mode: 'local' | 'hosted';
  auth: { supabase_url: string; supabase_key: string } | null;
  billing: boolean;
}

const ORG_KEY = 'blueprint:org';
let configPromise: Promise<ClientConfig> | null = null;
let clientPromise: Promise<SupabaseClient | null> | null = null;

export function loadConfig(): Promise<ClientConfig> {
  configPromise ??= fetch('/api/config')
    .then((response) => (response.ok ? (response.json() as Promise<ClientConfig>) : localConfig()))
    .catch(localConfig);
  return configPromise;
}

const localConfig = (): ClientConfig => ({ mode: 'local', auth: null, billing: false });

/** The Supabase client, loaded only in hosted mode so local use ships no auth code. */
export function supabase(): Promise<SupabaseClient | null> {
  clientPromise ??= loadConfig().then(async (config) => {
    if (!config.auth) return null;
    const { createClient } = await import('@supabase/supabase-js');
    return createClient(config.auth.supabase_url, config.auth.supabase_key, {
      auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
    });
  });
  return clientPromise;
}

export async function accessToken(): Promise<string | null> {
  const client = await supabase();
  if (!client) return null;
  const { data } = await client.auth.getSession();
  return data.session?.access_token ?? null;
}

export function currentOrg(): string | null {
  try {
    return localStorage.getItem(ORG_KEY);
  } catch {
    return null;
  }
}

export function chooseOrg(id: string | null): void {
  try {
    if (id) localStorage.setItem(ORG_KEY, id);
    else localStorage.removeItem(ORG_KEY);
  } catch {
    // Without storage the first organisation is used.
  }
}

/** Headers that tell the API who is asking and for which organisation. */
export async function authHeaders(): Promise<Record<string, string>> {
  const token = await accessToken();
  if (!token) return {};
  const org = currentOrg();
  return { Authorization: `Bearer ${token}`, ...(org ? { 'X-Blueprint-Org': org } : {}) };
}

export async function signOut(): Promise<void> {
  const client = await supabase();
  await client?.auth.signOut();
  chooseOrg(null);
  reloadAt('/app/login/');
}

/** A full page load, used when switching organisation or session so that no data
 *  from the previous one survives in memory. */
export function reloadAt(path: string): void {
  window.location.assign(path);
}
