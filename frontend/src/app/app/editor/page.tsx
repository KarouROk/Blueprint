import type { Metadata } from 'next';
import { Suspense } from 'react';
import { Editor } from '@/components/Editor';

export const metadata: Metadata = { title: 'Editor · Blueprint' };

export default function EditorPage() {
  // The editor reads ?spec= or ?template= from the URL, which is only known in the browser.
  return (
    <Suspense fallback={<div className="app" />}>
      <Editor />
    </Suspense>
  );
}
