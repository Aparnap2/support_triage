/**
 * Ticket List Component
 * Displays tickets with filtering, sorting, and bulk actions
 */

'use client';

import * as React from 'react';
import Link from 'next/link';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Search,
  Filter,
  ArrowUpDown,
  MoreHorizontal,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Checkbox } from '@/components/ui/checkbox';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Ticket,
  TicketFilters,
  TicketSort,
  TicketStatus,
  TicketPriority,
  TicketQueue,
  PaginatedResponse,
  BulkActionType,
} from '@/lib/types';
import { bulkAction } from '@/lib/api';

// Mock API functions - replace with actual API calls
async function fetchTickets(
  filters: TicketFilters,
  sort: TicketSort,
  page: number
): Promise<PaginatedResponse<Ticket>> {
  // Simulated response for development
  const mockTickets: Ticket[] = Array.from({ length: 20 }, (_, i) => ({
    id: `TKT-${String(i + 1).padStart(4, '0')}`,
    subject: [
      'Cannot access my account',
      'Billing discrepancy for March',
      'Feature request: Dark mode',
      'Integration not working',
      'Password reset not receiving email',
    ][i % 5],
    description: 'Customer reported an issue that needs attention.',
    status: ['open', 'pending', 'resolved', 'closed', 'open'][i % 5] as TicketStatus,
    priority: ['low', 'medium', 'high', 'critical', 'medium'][i % 5] as TicketPriority,
    queue: ['general', 'billing', 'technical', 'sales', 'technical'][i % 5] as TicketQueue,
    customerId: `cust-${i}`,
    customerName: ['John Doe', 'Jane Smith', 'Bob Wilson', 'Alice Brown', 'Charlie Davis'][i % 5],
    customerEmail: 'customer@example.com',
    assigneeId: i % 3 === 0 ? 'agent-1' : undefined,
    assigneeName: i % 3 === 0 ? 'Support Agent' : undefined,
    createdAt: new Date(Date.now() - i * 3600000).toISOString(),
    updatedAt: new Date(Date.now() - i * 1800000).toISOString(),
    tags: ['urgent', 'vip', 'new-customer'].slice(0, (i % 3) + 1),
    aiAnalysis: {
      intent: ['question', 'problem_report', 'feature_request'][i % 3] as any,
      sentiment: ['positive', 'neutral', 'negative'][i % 3] as any,
      priority: ['low', 'medium', 'high'][i % 3] as TicketPriority,
      confidence: 0.85 + Math.random() * 0.15,
      suggestedCategory: 'Technical Support',
      summary: 'Customer needs assistance with their account.',
    },
  }));

  return {
    data: mockTickets,
    total: 100,
    page,
    pageSize: 20,
    hasMore: page < 5,
  };
}

interface TicketListProps {
  onTicketSelect?: (ticketId: string) => void;
}

export function TicketList({ onTicketSelect }: TicketListProps) {
  const queryClient = useQueryClient();
  const [filters, setFilters] = React.useState<TicketFilters>({});
  const [sort, setSort] = React.useState<TicketSort>({
    field: 'createdAt',
    direction: 'desc',
  });
  const [page, setPage] = React.useState(1);
  const [selectedIds, setSelectedIds] = React.useState<Set<string>>(new Set());
  const [searchQuery, setSearchQuery] = React.useState('');

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['tickets', filters, sort, page],
    queryFn: () => fetchTickets(filters, sort, page),
  });

  const bulkMutation = useMutation({
    mutationFn: (payload: { ticketIds: string[]; action: BulkActionType; value: string }) =>
      bulkAction(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tickets'] });
      setSelectedIds(new Set());
    },
  });

  const handleFilterChange = (key: keyof TicketFilters, value: string) => {
    setFilters((prev) => ({
      ...prev,
      [key]: value === 'all' ? undefined : value,
    }));
    setPage(1);
  };

  const handleSortChange = (field: TicketSort['field']) => {
    setSort((prev) => ({
      field,
      direction: prev.field === field && prev.direction === 'asc' ? 'desc' : 'asc',
    }));
  };

  const handleSelectAll = () => {
    if (selectedIds.size === data?.data.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(data?.data.map((t) => t.id) || []));
    }
  };

  const handleSelectOne = (id: string) => {
    const newSet = new Set(selectedIds);
    if (newSet.has(id)) {
      newSet.delete(id);
    } else {
      newSet.add(id);
    }
    setSelectedIds(newSet);
  };

  const handleBulkAction = (action: BulkActionType, value: string = '') => {
    if (selectedIds.size === 0) return;
    bulkMutation.mutate({
      ticketIds: Array.from(selectedIds),
      action,
      value,
    });
  };

  const getPriorityColor = (priority: TicketPriority) => {
    const colors: Record<TicketPriority, string> = {
      low: 'bg-slate-100 text-slate-600',
      medium: 'bg-blue-100 text-blue-800',
      high: 'bg-amber-100 text-amber-800',
      critical: 'bg-red-100 text-red-800',
    };
    return colors[priority];
  };

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    const hours = Math.floor(diff / 3600000);
    const days = Math.floor(hours / 24);

    if (days > 0) return `${days}d ago`;
    if (hours > 0) return `${hours}h ago`;
    return 'Just now';
  };

  if (isError) {
    return (
      <Card className="m-6">
        <CardContent className="py-10">
          <div className="text-center text-red-600">
            Error loading tickets: {(error as Error).message}
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      {/* Filter Bar */}
      <Card>
        <CardContent className="p-4">
          <div className="flex flex-wrap gap-4 items-center">
            {/* Search */}
            <div className="relative flex-1 min-w-[200px]">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
              <Input
                placeholder="Search tickets..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-9"
              />
            </div>

            {/* Status Filter */}
            <Select
              value={filters.status?.[0] || 'all'}
              onValueChange={(v) => handleFilterChange('status', v)}
            >
              <SelectTrigger className="w-[140px]">
                <SelectValue placeholder="Status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Status</SelectItem>
                <SelectItem value="open">Open</SelectItem>
                <SelectItem value="pending">Pending</SelectItem>
                <SelectItem value="resolved">Resolved</SelectItem>
                <SelectItem value="closed">Closed</SelectItem>
              </SelectContent>
            </Select>

            {/* Priority Filter */}
            <Select
              value={filters.priority?.[0] || 'all'}
              onValueChange={(v) => handleFilterChange('priority', v)}
            >
              <SelectTrigger className="w-[140px]">
                <SelectValue placeholder="Priority" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Priority</SelectItem>
                <SelectItem value="critical">Critical</SelectItem>
                <SelectItem value="high">High</SelectItem>
                <SelectItem value="medium">Medium</SelectItem>
                <SelectItem value="low">Low</SelectItem>
              </SelectContent>
            </Select>

            {/* Queue Filter */}
            <Select
              value={filters.queue || 'all'}
              onValueChange={(v) => handleFilterChange('queue', v)}
            >
              <SelectTrigger className="w-[140px]">
                <SelectValue placeholder="Queue" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Queues</SelectItem>
                <SelectItem value="general">General</SelectItem>
                <SelectItem value="billing">Billing</SelectItem>
                <SelectItem value="technical">Technical</SelectItem>
                <SelectItem value="sales">Sales</SelectItem>
              </SelectContent>
            </Select>

            {/* Bulk Actions */}
            {selectedIds.size > 0 && (
              <div className="flex gap-2 ml-auto">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleBulkAction('update_status', 'pending')}
                  disabled={bulkMutation.isPending}
                >
                  Mark Pending
                </Button>
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => handleBulkAction('delete')}
                  disabled={bulkMutation.isPending}
                >
                  Delete Selected
                </Button>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Ticket Table */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between">
            <CardTitle className="text-lg">
              Tickets
              {data && (
                <span className="ml-2 text-sm font-normal text-slate-500">
                  ({data.total} total)
                </span>
              )}
            </CardTitle>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                size="icon"
                onClick={() => handleSortChange('createdAt')}
                className={sort.field === 'createdAt' ? 'bg-slate-100' : ''}
              >
                <ArrowUpDown className="h-4 w-4" />
              </Button>
              <Button variant="ghost" size="icon">
                <Filter className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="py-10 text-center text-slate-500">Loading tickets...</div>
          ) : (
            <div className="border rounded-lg overflow-hidden">
              <table className="w-full">
                <thead className="bg-slate-50 border-b">
                  <tr>
                    <th className="w-10 px-4 py-3">
                      <Checkbox
                        checked={
                          data?.data.length !== 0 &&
                          selectedIds.size === data?.data.length
                        }
                        onCheckedChange={handleSelectAll}
                      />
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-slate-600">
                      Ticket
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-slate-600">
                      Customer
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-slate-600">
                      Status
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-slate-600">
                      Priority
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-slate-600">
                      Queue
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-slate-600">
                      AI Analysis
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-slate-600">
                      Updated
                    </th>
                    <th className="w-10 px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data?.data.map((ticket) => (
                    <tr
                      key={ticket.id}
                      className="hover:bg-slate-50 transition-colors"
                    >
                      <td className="px-4 py-3">
                        <Checkbox
                          checked={selectedIds.has(ticket.id)}
                          onCheckedChange={() => handleSelectOne(ticket.id)}
                        />
                      </td>
                      <td className="px-4 py-3">
                        <Link
                          href={`/tickets/${ticket.id}`}
                          className="block hover:text-blue-600"
                        >
                          <div className="font-medium">{ticket.id}</div>
                          <div className="text-sm text-slate-600 truncate max-w-[300px]">
                            {ticket.subject}
                          </div>
                        </Link>
                      </td>
                      <td className="px-4 py-3">
                        <div className="text-sm">{ticket.customerName}</div>
                        <div className="text-xs text-slate-500">
                          {ticket.customerEmail}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={ticket.status} className="capitalize">
                          {ticket.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3">
                        <Badge
                          variant={ticket.priority}
                          className={`capitalize ${getPriorityColor(ticket.priority)}`}
                        >
                          {ticket.priority}
                        </Badge>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant="secondary" className="capitalize">
                          {ticket.queue}
                        </Badge>
                      </td>
                      <td className="px-4 py-3">
                        {ticket.aiAnalysis && (
                          <div className="flex gap-1 flex-wrap">
                            <Badge variant={ticket.aiAnalysis.sentiment} className="text-xs">
                              {ticket.aiAnalysis.sentiment}
                            </Badge>
                            <Badge variant="secondary" className="text-xs">
                              {ticket.aiAnalysis.intent}
                            </Badge>
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-sm text-slate-500">
                        {formatDate(ticket.updatedAt)}
                      </td>
                      <td className="px-4 py-3">
                        <Button variant="ghost" size="icon" className="h-8 w-8">
                          <MoreHorizontal className="h-4 w-4" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {data?.data.length === 0 && (
                <div className="py-10 text-center text-slate-500">
                  No tickets found matching your criteria.
                </div>
              )}
            </div>
          )}

          {/* Pagination */}
          {data && data.total > data.pageSize && (
            <div className="flex items-center justify-between mt-4 pt-4 border-t">
              <div className="text-sm text-slate-500">
                Showing {(page - 1) * data.pageSize + 1} to{' '}
                {Math.min(page * data.pageSize, data.total)} of {data.total}
              </div>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => p + 1)}
                  disabled={!data.hasMore}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
