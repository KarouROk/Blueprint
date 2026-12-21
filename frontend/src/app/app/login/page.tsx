import type { Metadata } from 'next';
import { Login } from '@/components/Login';

export const metadata: Metadata = { title: 'Sign in · Blueprint' };

export default function LoginPage() {
  return <Login />;
}
