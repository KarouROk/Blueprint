'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

// --------------------------------------------------------------------------
// Toasts: short notices at the bottom of the screen, optionally with an action
// such as "Undo". Errors stay longer than confirmations.
// --------------------------------------------------------------------------

export interface ToastOptions {
  tone?: 'info' | 'error';
  action?: { label: string; run: () => void };
  duration?: number;
}

interface Toast extends ToastOptions {
  id: number;
  text: string;
  leaving: boolean;
}

interface ConfirmOptions {
  title: string;
  body?: string;
  confirm: string;
  danger?: boolean;
}

interface Feedback {
  toast: (text: string, options?: ToastOptions) => void;
  confirm: (options: ConfirmOptions) => Promise<boolean>;
}

const FeedbackContext = createContext<Feedback>({
  toast: () => {},
  confirm: async () => false,
});

export const useFeedback = () => useContext(FeedbackContext);

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [dialog, setDialog] = useState<(ConfirmOptions & { resolve: (ok: boolean) => void }) | null>(null);
  const nextId = useRef(0);

  const dismiss = useCallback((id: number) => {
    setToasts((all) => all.map((t) => (t.id === id ? { ...t, leaving: true } : t)));
    window.setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), 240);
  }, []);

  const toast = useCallback(
    (text: string, options: ToastOptions = {}) => {
      const id = ++nextId.current;
      const duration = options.duration ?? (options.tone === 'error' ? 7000 : options.action ? 6000 : 3500);
      // Keep at most three on screen; the oldest goes first.
      setToasts((all) => [...all.slice(-2), { ...options, id, text, leaving: false }]);
      window.setTimeout(() => dismiss(id), duration);
    },
    [dismiss],
  );

  const confirm = useCallback(
    (options: ConfirmOptions) => new Promise<boolean>((resolve) => setDialog({ ...options, resolve })),
    [],
  );

  const value = useMemo(() => ({ toast, confirm }), [toast, confirm]);

  return (
    <FeedbackContext.Provider value={value}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast${t.tone === 'error' ? ' is-error' : ''}${t.leaving ? ' is-leaving' : ''}`}>
            <span className="toast-text">{t.text}</span>
            {t.action && (
              <button
                type="button"
                onClick={() => {
                  t.action?.run();
                  dismiss(t.id);
                }}
              >
                {t.action.label}
              </button>
            )}
          </div>
        ))}
      </div>
      {dialog && (
        <ConfirmDialog
          {...dialog}
          onClose={(ok) => {
            dialog.resolve(ok);
            setDialog(null);
          }}
        />
      )}
    </FeedbackContext.Provider>
  );
}

function ConfirmDialog({ title, body, confirm, danger, onClose }: ConfirmOptions & { onClose: (ok: boolean) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className="dialog"
      aria-labelledby="dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose(false);
      }}
      onClick={(event) => {
        // A click on the backdrop lands on the dialog element itself.
        if (event.target === ref.current) onClose(false);
      }}
    >
      <h2 id="dialog-title">{title}</h2>
      {body && <p>{body}</p>}
      <div className="button-row">
        <button type="button" onClick={() => onClose(false)}>
          Cancel
        </button>
        <button type="button" className={danger ? 'is-danger is-solid' : 'is-primary'} onClick={() => onClose(true)} autoFocus>
          {confirm}
        </button>
      </div>
    </dialog>
  );
}
