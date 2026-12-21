'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';
import { AccountMenu, useAccount } from '@/components/Account';
import { Brand } from '@/components/Brand';
import { useFeedback } from '@/components/Feedback';
import { ShapePreview } from '@/components/ShapePreview';
import { ThemeToggle } from '@/components/ThemeToggle';
import { api } from '@/lib/api';
import { plural, relativeTime } from '@/lib/format';
import type { SpecSummary, TemplateSummary } from '@/lib/types';

type Sort = 'recent' | 'name' | 'problems';


function status(spec: SpecSummary): { label: string; tone: string } {
  if (!spec.readable) return { label: 'Unreadable', tone: 'error' };
  if (spec.errors) return { label: plural(spec.errors, 'error'), tone: 'error' };
  if (spec.warnings) return { label: plural(spec.warnings, 'warning'), tone: 'warning' };
  return { label: 'Valid', tone: 'valid' };
}

export function Dashboard() {
  const router = useRouter();
  const { toast } = useFeedback();
  const { org } = useAccount();
  const [specs, setSpecs] = useState<SpecSummary[] | null>(null);
  const [templates, setTemplates] = useState<TemplateSummary[]>([]);
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<Sort>('recent');

  useEffect(() => {
    api
      .listSpecs()
      .then(setSpecs)
      .catch((error: Error) => {
        setSpecs([]);
        toast(`Cannot reach the Blueprint API: ${error.message}`, { tone: 'error' });
      });
    api.listTemplates().then(setTemplates).catch(() => setTemplates([]));
  }, [toast]);

  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const matches = (specs ?? []).filter(
      (s) => !needle || [s.name, s.id, s.description].some((text) => text.toLowerCase().includes(needle)),
    );
    const problems = (s: SpecSummary) => (s.readable ? s.errors * 1000 + s.warnings : 1e9);
    return matches.sort((a, b) =>
      sort === 'name'
        ? a.name.localeCompare(b.name)
        : sort === 'problems'
          ? problems(b) - problems(a)
          : (b.updated_at ?? '').localeCompare(a.updated_at ?? ''),
    );
  }, [specs, query, sort]);

  const empty = specs !== null && specs.length === 0;

  return (
    <div className="page">
      <header className="app-header">
        <Brand />
        <nav className="app-nav" aria-label="Main">
          <Link href="/app/" aria-current="page">
            Workflows
          </Link>
          <a href="#templates">Templates</a>
        </nav>
        <div className="toolbar-spacer" />
        <AccountMenu />
        <ThemeToggle />
      </header>

      <main className="dashboard">
        <section className="dash-head">
          <div>
            <h1>Workflows</h1>
            <p className="muted">
              {specs === null
                ? 'Loading…'
                : empty
                  ? 'Nothing here yet. Start from a template below or from a blank sheet.'
                  : `${plural(specs.length, 'workflow')} in ${org ? org.name : 'this workspace'}, checked on every change.`}
            </p>
          </div>
          <Link href="/app/editor/?new=1" className="button is-primary">
            New workflow
          </Link>
        </section>

        {!empty && (
          <section aria-label="Your workflows">
            <div className="dash-filters">
              <label className="search">
                <span className="visually-hidden">Search workflows</span>
                <svg viewBox="0 0 20 20" aria-hidden="true">
                  <circle cx="9" cy="9" r="5.5" />
                  <path d="m13.2 13.2 3.3 3.3" />
                </svg>
                <input
                  type="search"
                  placeholder="Search by name or description"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              <label className="sort">
                <span className="visually-hidden">Sort by</span>
                <select value={sort} onChange={(event) => setSort(event.target.value as Sort)}>
                  <option value="recent">Last edited</option>
                  <option value="name">Name</option>
                  <option value="problems">Most problems</option>
                </select>
              </label>
            </div>

            <ul className="spec-list">
              {specs === null &&
                [0, 1, 2].map((i) => (
                  <li key={i} className="spec-row is-loading" aria-hidden="true">
                    <div className="skeleton thumb" />
                    <div className="skeleton line" />
                  </li>
                ))}
              {shown.map((spec, index) => {
                const { label, tone } = status(spec);
                return (
                  <li key={spec.id} className="spec-row" style={{ animationDelay: `${Math.min(index, 12) * 35}ms` }}>
                    <Link
                      href={spec.readable ? `/app/editor/?spec=${encodeURIComponent(spec.id)}` : '#'}
                      aria-disabled={!spec.readable}
                      className="spec-link"
                    >
                      <ShapePreview preview={spec.preview} className="thumb" />
                      <span className="spec-main">
                        <span className="spec-name">{spec.name}</span>
                        <span className="spec-desc">{spec.description || `${spec.id}.json`}</span>
                      </span>
                      <span className="spec-counts">
                        {plural(spec.states, 'state')}
                        <br />
                        {plural(spec.transitions, 'transition')}
                      </span>
                      <span className={`pill is-${tone}`}>{label}</span>
                      <span className="spec-time">{relativeTime(spec.updated_at)}</span>
                    </Link>
                  </li>
                );
              })}
              {specs !== null && shown.length === 0 && (
                <li className="spec-none">No workflow matches “{query}”. Try another word or clear the search.</li>
              )}
            </ul>
          </section>
        )}

        <section id="templates" className="templates" aria-labelledby="templates-title">
          <h2 id="templates-title">Start from a template</h2>
          <p className="muted">Each one is a complete, valid workflow with actors, guards and rules. Make it yours, then save.</p>
          <div className="template-grid">
            <button type="button" className="template is-blank" onClick={() => router.push('/app/editor/?new=1')}>
              <span className="template-thumb blank-thumb" aria-hidden="true">
                <span>+</span>
              </span>
              <span className="template-name">Blank workflow</span>
              <span className="template-desc">One start state and an empty sheet.</span>
            </button>
            {templates.map((template) => (
              <button
                key={template.id}
                type="button"
                className="template"
                onClick={() => router.push(`/app/editor/?template=${encodeURIComponent(template.id)}`)}
              >
                <span className="template-thumb">
                  <ShapePreview preview={template.preview} />
                </span>
                <span className="template-category">{template.category}</span>
                <span className="template-name">{template.name}</span>
                <span className="template-desc">{template.description}</span>
                <span className="template-meta">
                  {plural(template.states, 'state')}, {plural(template.actors.length, 'actor')}
                </span>
              </button>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
