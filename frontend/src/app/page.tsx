'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';

export default function Home() {
  const router = useRouter();
  useEffect(() => router.replace('/app/'), [router]);
  return (
    <p className="redirect">
      <Link href="/app/">Open your workflows</Link>
    </p>
  );
}
