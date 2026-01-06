/**
 * Dashboard Page
 * Overview of ticket management with statistics and quick actions
 */

'use client';

import * as React from 'react';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import {
  Ticket,
  Clock,
  CheckCircle,
  AlertCircle,
  TrendingUp,
  ArrowRight,
  Zap,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { TicketList } from '@/components/tickets/ticket-list';
import { DashboardStats } from '@/lib/types';

// Mock dashboard stats
async function fetchDashboardStats(): Promise<DashboardStats> {
  return {
    totalTickets: 1247,
    openTickets: 156,
    pendingTickets: 43,
    resolvedToday: 28,
    avgResponseTime: 2.4,
    ticketsByPriority: {
      low: 45,
      medium: 67,
      high: 32,
      critical: 12,
    },
    ticketsByQueue: {
      general: 34,
      billing: 28,
      technical: 67,
      sales: 27,
    },
  };
}

// Mock recent tickets
async function fetchRecentTickets() {
  return Array.from({ length: 5 }, (_, i) => ({
    id: `TKT-${String(i + 1).padStart(4, '0')}`,
    subject: ['Cannot access my account', 'Billing question', 'Feature request'][
      i % 3
    ],
    status: ['open', 'pending', 'resolved'][i % 3] as 'open' | 'pending' | 'resolved',
    priority: ['critical', 'high', 'medium', 'low'][i % 4] as 'critical' | 'high' | 'medium' | 'low',
    createdAt: new Date(Date.now() - i * 3600000).toISOString(),
  }));
}

export default function DashboardPage() {
  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ['dashboard-stats'],
    queryFn: fetchDashboardStats,
  });

  const { data: recentTickets } = useQuery({
    queryKey: ['recent-tickets'],
    queryFn: fetchRecentTickets,
  });

  const statCards = [
    {
      title: 'Open Tickets',
      value: stats?.openTickets || 0,
      icon: Ticket,
      color: 'text-blue-600',
      bgColor: 'bg-blue-100',
      change: '+12%',
      trend: 'up',
    },
    {
      title: 'Pending Review',
      value: stats?.pendingTickets || 0,
      icon: Clock,
      color: 'text-amber-600',
      bgColor: 'bg-amber-100',
      change: '-5%',
      trend: 'down',
    },
    {
      title: 'Resolved Today',
      value: stats?.resolvedToday || 0,
      icon: CheckCircle,
      color: 'text-emerald-600',
      bgColor: 'bg-emerald-100',
      change: '+8%',
      trend: 'up',
    },
    {
      title: 'Avg Response',
      value: `${stats?.avgResponseTime || 0}h`,
      icon: TrendingUp,
      color: 'text-purple-600',
      bgColor: 'bg-purple-100',
      change: '-0.5h',
      trend: 'down',
    },
  ];

  return (
    <div className="space-y-8">
      {/* Page Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <p className="text-slate-600 mt-1">
            Overview of your support ticket queue
          </p>
        </div>
        <Link href="/tickets">
          <Button>
            View All Tickets
            <ArrowRight className="h-4 w-4 ml-2" />
          </Button>
        </Link>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {statCards.map((stat) => (
          <Card key={stat.title}>
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-slate-600">{stat.title}</p>
                  {statsLoading ? (
                    <div className="h-8 w-20 bg-slate-100 animate-pulse rounded mt-1" />
                  ) : (
                    <p className="text-3xl font-bold mt-1">{stat.value}</p>
                  )}
                </div>
                <div className={`p-3 rounded-full ${stat.bgColor}`}>
                  <stat.icon className={`h-6 w-6 ${stat.color}`} />
                </div>
              </div>
              <div className="flex items-center gap-1 mt-4 text-sm">
                <span
                  className={
                    stat.trend === 'up'
                      ? 'text-emerald-600'
                      : 'text-red-600'
                  }
                >
                  {stat.change}
                </span>
                <span className="text-slate-500">vs last week</span>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Priority Distribution */}
        <Card>
          <CardHeader>
            <CardTitle>Tickets by Priority</CardTitle>
            <CardDescription>Current queue distribution</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {statsLoading ? (
              <div className="space-y-3">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="h-8 bg-slate-100 animate-pulse rounded" />
                ))}
              </div>
            ) : (
              <>
                {Object.entries(stats?.ticketsByPriority || {}).map(
                  ([priority, count]) => {
                    const total = Object.values(
                      stats?.ticketsByPriority || {}
                    ).reduce((a, b) => a + b, 0);
                    const percentage = total > 0 ? (count / total) * 100 : 0;

                    const colors: Record<string, string> = {
                      critical: 'bg-red-500',
                      high: 'bg-amber-500',
                      medium: 'bg-blue-500',
                      low: 'bg-slate-400',
                    };

                    return (
                      <div key={priority}>
                        <div className="flex items-center justify-between text-sm mb-1">
                          <span className="capitalize">{priority}</span>
                          <span className="text-slate-500">{count}</span>
                        </div>
                        <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className={`h-full ${colors[priority]} rounded-full transition-all`}
                            style={{ width: `${percentage}%` }}
                          />
                        </div>
                      </div>
                    );
                  }
                )}
              </>
            )}
          </CardContent>
        </Card>

        {/* Queue Distribution */}
        <Card>
          <CardHeader>
            <CardTitle>Tickets by Queue</CardTitle>
            <CardDescription>Distribution across departments</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {statsLoading ? (
              <div className="space-y-3">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="h-8 bg-slate-100 animate-pulse rounded" />
                ))}
              </div>
            ) : (
              <>
                {Object.entries(stats?.ticketsByQueue || {}).map(
                  ([queue, count]) => {
                    const total = Object.values(
                      stats?.ticketsByQueue || {}
                    ).reduce((a, b) => a + b, 0);
                    const percentage = total > 0 ? (count / total) * 100 : 0;

                    return (
                      <div key={queue}>
                        <div className="flex items-center justify-between text-sm mb-1">
                          <span className="capitalize">{queue}</span>
                          <span className="text-slate-500">{count}</span>
                        </div>
                        <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-slate-600 rounded-full transition-all"
                            style={{ width: `${percentage}%` }}
                          />
                        </div>
                      </div>
                    );
                  }
                )}
              </>
            )}
          </CardContent>
        </Card>

        {/* Recent Tickets */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>Recent Tickets</CardTitle>
                <CardDescription>Latest activity</CardDescription>
              </div>
              <Link href="/tickets">
                <Button variant="ghost" size="sm">
                  View All
                </Button>
              </Link>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {recentTickets?.map((ticket) => (
                <Link
                  key={ticket.id}
                  href={`/tickets/${ticket.id}`}
                  className="flex items-center justify-between p-3 rounded-lg hover:bg-slate-50 transition-colors"
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-sm">{ticket.id}</span>
                      <Badge
                        variant={
                          ticket.priority === 'critical'
                            ? 'destructive'
                            : ticket.priority === 'high'
                            ? 'warning'
                            : 'secondary'
                        }
                        className="text-xs"
                      >
                        {ticket.priority}
                      </Badge>
                    </div>
                    <p className="text-sm text-slate-600 truncate mt-1">
                      {ticket.subject}
                    </p>
                  </div>
                  <ArrowRight className="h-4 w-4 text-slate-400 ml-2" />
                </Link>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Quick Actions */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Zap className="h-5 w-5 text-amber-500" />
            Quick Actions
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Link
              href="/tickets?status=open"
              className="flex items-center gap-3 p-4 rounded-lg border hover:bg-slate-50 transition-colors"
            >
              <div className="p-2 bg-blue-100 rounded-lg">
                <AlertCircle className="h-5 w-5 text-blue-600" />
              </div>
              <div>
                <div className="font-medium">Review Open Tickets</div>
                <div className="text-sm text-slate-500">
                  {stats?.openTickets || 0} tickets waiting
                </div>
              </div>
            </Link>
            <Link
              href="/tickets?priority=critical"
              className="flex items-center gap-3 p-4 rounded-lg border hover:bg-slate-50 transition-colors"
            >
              <div className="p-2 bg-red-100 rounded-lg">
                <AlertCircle className="h-5 w-5 text-red-600" />
              </div>
              <div>
                <div className="font-medium">Critical Priority</div>
                <div className="text-sm text-slate-500">
                  {stats?.ticketsByPriority.critical || 0} urgent tickets
                </div>
              </div>
            </Link>
            <Link
              href="/tickets?status=pending"
              className="flex items-center gap-3 p-4 rounded-lg border hover:bg-slate-50 transition-colors"
            >
              <div className="p-2 bg-amber-100 rounded-lg">
                <Clock className="h-5 w-5 text-amber-600" />
              </div>
              <div>
                <div className="font-medium">Pending Review</div>
                <div className="text-sm text-slate-500">
                  {stats?.pendingTickets || 0} drafts awaiting
                </div>
              </div>
            </Link>
          </div>
        </CardContent>
      </Card>

      {/* Ticket List */}
      <TicketList />
    </div>
  );
}
