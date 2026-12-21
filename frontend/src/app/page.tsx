import type { Metadata } from 'next';
import { Landing } from '@/components/Landing';

export const metadata: Metadata = {
  title: 'Blueprint: workflow specifications your coding agents can check',
  description:
    'Turn business rules into a checked specification. Blueprint validates and simulates workflows, writes the test scenarios and serves them to AI agents over MCP.',
};

export default function Home() {
  return <Landing />;
}
