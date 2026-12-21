// Typed wrappers around the Blueprint HTTP API.
import type {
  AssistantStatus,
  GenerationResult,
  ScenarioSuite,
  SimulationResult,
  SpecSummary,
  Invitation,
  Me,
  Org,
  Progress,
  Step,
  Team,
  TemplateSummary,
  ValidationReport,
  Value,
  WorkflowSpec,
} from './types';

import { authHeaders, reloadAt } from './session';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status = 0,
  ) {
    super(message);
  }
}

// Signed-out or expired sessions in hosted mode go back to the sign-in page.
function signInAgain(status: number) {
  if (status === 401 && typeof window !== 'undefined' && !window.location.pathname.startsWith('/app/login')) {
    const back = encodeURIComponent(window.location.pathname + window.location.search);
    reloadAt(`/app/login/?next=${back}`);
  }
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal) {
  const response = await fetch(`/api${path}`, {
    method,
    headers: { ...(await authHeaders()), ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    signInAgain(response.status);
    throw new ApiError(describe(payload?.detail, response.status), response.status);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function describe(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const { loc = [], msg = 'Invalid request' } = detail[0] as { loc?: unknown[]; msg?: string };
    const where = loc.filter((part) => part !== 'body').join('.');
    return where ? `${msg} (at ${where})` : msg;
  }
  return `Request failed (${status})`;
}

/** POST and read a newline-delimited JSON stream, calling onLine for each object. */
async function stream<T>(path: string, body: unknown, onLine: (line: T) => void, signal?: AbortSignal) {
  const response = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { ...(await authHeaders()), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    const payload = await response.json().catch(() => null);
    signInAgain(response.status);
    throw new ApiError(describe(payload?.detail, response.status), response.status);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (value) buffer += value;
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';
    for (const line of lines) if (line.trim()) onLine(JSON.parse(line) as T);
    if (done) break;
  }
  if (buffer.trim()) onLine(JSON.parse(buffer) as T);
}

export const api = {
  listSpecs: () => request<SpecSummary[]>('GET', '/specs'),
  getSpec: (id: string) => request<WorkflowSpec>('GET', `/specs/${encodeURIComponent(id)}`),
  saveSpec: (spec: WorkflowSpec) =>
    request<{ spec: WorkflowSpec; report: ValidationReport }>(
      'PUT',
      `/specs/${encodeURIComponent(spec.id)}`,
      spec,
    ),
  deleteSpec: (id: string) => request<void>('DELETE', `/specs/${encodeURIComponent(id)}`),
  listTemplates: () => request<TemplateSummary[]>('GET', '/templates'),
  getTemplate: (id: string) => request<WorkflowSpec>('GET', `/templates/${encodeURIComponent(id)}`),
  validate: (spec: WorkflowSpec, signal?: AbortSignal) =>
    request<ValidationReport>('POST', '/validate', spec, signal),
  simulate: (spec: WorkflowSpec, steps: Step[], context: Record<string, Value>) =>
    request<SimulationResult>('POST', '/simulate', { spec, steps, context }),
  scenarios: (spec: WorkflowSpec) => request<ScenarioSuite>('POST', '/scenarios', spec),
  mermaid: (spec: WorkflowSpec) =>
    request<{ mermaid: string }>('POST', '/export/mermaid', spec).then((r) => r.mermaid),
  assistantStatus: () => request<AssistantStatus>('GET', '/assistant'),
  generate: (requirements: string, baseSpec: WorkflowSpec | null) =>
    request<GenerationResult>('POST', '/assistant/generate', {
      requirements,
      base_spec: baseSpec,
    }),
  me: () => request<Me>('GET', '/me'),
  createOrg: (name: string) => request<Org>('POST', '/orgs', { name }),
  team: (orgId: string) => request<Team>('GET', `/orgs/${orgId}/team`),
  invite: (orgId: string, email: string, role: 'admin' | 'member') =>
    request<Invitation>('POST', `/orgs/${orgId}/invitations`, { email, role }),
  revokeInvitation: (orgId: string, token: string) => request<void>('DELETE', `/orgs/${orgId}/invitations/${token}`),
  removeMember: (orgId: string, userId: string) => request<void>('DELETE', `/orgs/${orgId}/members/${userId}`),
  checkout: (orgId: string) => request<{ url: string }>('POST', `/orgs/${orgId}/billing/checkout`),
  billingPortal: (orgId: string) => request<{ url: string }>('POST', `/orgs/${orgId}/billing/portal`),
  acceptInvitation: (token: string) => request<Org>('POST', `/invitations/${encodeURIComponent(token)}/accept`),
  joinWaitlist: (signup: { email: string; company?: string; role?: string; use_case?: string; website?: string }) =>
    request<{ ok: boolean }>('POST', '/waitlist', signup),
  generateStream: (
    requirements: string,
    baseSpec: WorkflowSpec | null,
    onProgress: (progress: Progress) => void,
    signal?: AbortSignal,
  ) => stream<Progress>('/assistant/generate/stream', { requirements, base_spec: baseSpec }, onProgress, signal),
};
