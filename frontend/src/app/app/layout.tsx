import type { ReactNode } from 'react';
import { AccountGate } from '@/components/Account';

export default function AppLayout({ children }: { children: ReactNode }) {
  return <AccountGate>{children}</AccountGate>;
}
