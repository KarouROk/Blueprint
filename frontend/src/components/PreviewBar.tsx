import { Panel } from '@xyflow/react';
import type { DraftDiff } from '@/lib/diff';
import type { Draft } from '@/panels/AssistantPanel';

interface PreviewBarProps {
  draft: Draft;
  diff: DraftDiff;
  onApply: () => void;
  onDiscard: () => void;
}

/** Floats over the canvas while an assistant draft is previewed. */
export function PreviewBar({ draft, diff, onApply, onDiscard }: PreviewBarProps) {
  const { added, removed, changed } = diff.counts;
  return (
    <Panel position="top-center" className="preview-bar" role="region" aria-label="Assistant draft preview">
      <span className="preview-title">{draft.base ? 'Previewing the assistant’s changes' : 'Previewing a new draft'}</span>
      {draft.base ? (
        <span className="preview-counts">
          {added > 0 && <span className="is-added">{added} new</span>}
          {removed > 0 && <span className="is-removed">{removed} removed</span>}
          {changed > 0 && <span className="is-changed">{changed} changed</span>}
          {added + removed + changed === 0 && <span>No changes to states or transitions</span>}
        </span>
      ) : (
        <span className="preview-counts">
          <span>
            {draft.spec.states.length} states, {draft.spec.transitions.length} transitions
          </span>
        </span>
      )}
      <span className="preview-actions">
        <button type="button" onClick={onDiscard}>
          Discard
        </button>
        <button type="button" className="is-primary" onClick={onApply}>
          Apply draft
        </button>
      </span>
    </Panel>
  );
}
