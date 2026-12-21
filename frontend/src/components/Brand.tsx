import Link from 'next/link';

/** The Blueprint mark: an initial dot leading into a state. */
export function Brand({ href = '/app/' }: { href?: string }) {
  return (
    <Link href={href} className="brand" aria-label="Blueprint, all workflows">
      <svg viewBox="0 0 32 32" aria-hidden="true">
        <circle cx="8" cy="16" r="3.5" />
        <path d="M11.5 16h6" />
        <rect x="18" y="10" width="11" height="12" rx="3.5" />
      </svg>
      <span>Blueprint</span>
    </Link>
  );
}
