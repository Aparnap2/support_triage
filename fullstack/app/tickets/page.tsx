/**
 * Tickets List Page
 * Main page for viewing and managing support tickets
 */

'use client';

import * as React from 'react';
import Link from 'next/link';
import { TicketList } from '@/components/tickets/ticket-list';
import { Button } from '@/components/ui/button';
import { Plus } from 'lucide-react';

export default function TicketsPage() {
  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Tickets</h1>
          <p className="text-slate-600 mt-1">
            View and manage all support tickets
          </p>
        </div>
        <Button>
          <Plus className="h-4 w-4 mr-2" />
          Create Ticket
        </Button>
      </div>

      {/* Breadcrumb / Navigation */}
      <nav className="text-sm">
        <ol className="flex items-center gap-2 text-slate-500">
          <li>
            <Link href="/dashboard" className="hover:text-slate-900">
              Dashboard
            </Link>
          </li>
          <li>/</li>
          <li className="text-slate-900">Tickets</li>
        </ol>
      </nav>

      {/* Ticket List */}
      <TicketList />
    </div>
  );
}
