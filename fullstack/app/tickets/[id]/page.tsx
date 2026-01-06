/**
 * Ticket Detail Page
 * Individual ticket view with conversation and AI analysis
 */

import { TicketDetail } from '@/components/tickets/ticket-detail';
import { notFound } from 'next/navigation';

// Enable dynamic params for this page
export const dynamic = 'force-dynamic';

interface TicketPageProps {
  params: Promise<{ id: string }>;
}

export default async function TicketPage({ params }: TicketPageProps) {
  const { id } = await params;

  // Validate ticket ID format
  if (!id || !id.startsWith('TKT-')) {
    notFound();
  }

  return (
    <div className="space-y-6">
      {/* Breadcrumb / Navigation */}
      <nav className="text-sm">
        <ol className="flex items-center gap-2 text-slate-500">
          <a href="/dashboard" className="hover:text-slate-900">
            Dashboard
          </a>
          <li>/</li>
          <a href="/tickets" className="hover:text-slate-900">
            Tickets
          </a>
          <li>/</li>
          <li className="text-slate-900">{id}</li>
        </ol>
      </nav>

      {/* Ticket Detail Component */}
      <TicketDetail ticketId={id} />
    </div>
  );
}
