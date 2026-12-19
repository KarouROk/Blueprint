import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import '@fontsource/roboto/400.css';
import '@fontsource/roboto/500.css';
import '@fontsource/roboto/700.css';
import '@fontsource/roboto-mono/400.css';
import '@fontsource/roboto-mono/500.css';
import '@xyflow/react/dist/base.css';
import './globals.css';
import { themeScript } from '@/lib/theme';

export const metadata: Metadata = {
  title: 'Blueprint',
  description: 'Design, validate and simulate workflow specifications.',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
