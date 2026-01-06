import { QueryProvider } from '@/components/providers/query-provider';
import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Support Triage',
  description: 'AI-powered support ticket management system',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50">
        <QueryProvider>{children}</QueryProvider>
      </body>
    </html>
  );
}
