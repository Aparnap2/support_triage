/**
 * Ticket Detail Component
 * Displays ticket information with conversation view and AI analysis
 */

'use client';

import * as React from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { format } from 'date-fns';
import {
  ArrowLeft,
  Clock,
  User,
  Tag,
  MessageSquare,
  Sparkles,
  CheckCircle,
  XCircle,
  Edit,
  Send,
  RefreshCw,
} from 'lucide-react';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Ticket,
  Message,
  AIAnalysis,
  TicketStatus,
  TicketPriority,
  TicketQueue,
} from '@/lib/types';
import {
  updateTicket,
  createMessage,
  generateDraftResponse,
  approveDraft,
  rejectDraft,
  submitEditedDraft,
} from '@/lib/api';
import { DraftReview } from './draft-review';

// Mock fetch functions - replace with actual API calls
async function fetchTicket(id: string): Promise<Ticket> {
  return {
    id,
    subject: 'Cannot access my account after password reset',
    description:
      'I tried to reset my password yesterday but now I cannot log in at all. I have tried multiple browsers and clearing cache but nothing works. Please help as I have an important presentation tomorrow.',
    status: 'open',
    priority: 'high',
    queue: 'technical',
    customerId: 'cust-123',
    customerName: 'John Doe',
    customerEmail: 'john.doe@example.com',
    createdAt: new Date(Date.now() - 86400000).toISOString(),
    updatedAt: new Date(Date.now() - 3600000).toISOString(),
    tags: ['urgent', 'account-issue'],
    aiAnalysis: {
      intent: 'account_issue',
      sentiment: 'negative',
      priority: 'high',
      confidence: 0.92,
      suggestedCategory: 'Account Access',
      summary:
        'Customer unable to access account after password reset attempt. High urgency due to presentation deadline.',
      suggestedResponse:
        "I understand how frustrating this must be, especially with your presentation tomorrow. Let's get you back into your account immediately. Could you please try accessing your account using this temporary link: [link]. If that doesn't work, I'll escalate this to our technical team right away for immediate assistance.",
    },
    messages: [
      {
        id: 'msg-1',
        ticketId: id,
        content:
          'I tried to reset my password yesterday but now I cannot log in at all. I have tried multiple browsers and clearing cache but nothing works. Please help as I have an important presentation tomorrow.',
        sender: 'customer',
        senderName: 'John Doe',
        createdAt: new Date(Date.now() - 86400000).toISOString(),
      },
      {
        id: 'msg-2',
        ticketId: id,
        content:
          'Hi John, thank you for reaching out. I understand the urgency here. Let me check your account status and help you regain access.',
        sender: 'agent',
        senderName: 'Support Agent',
        createdAt: new Date(Date.now() - 82800000).toISOString(),
      },
      {
        id: 'msg-3',
        ticketId: id,
        content: 'Any update? My presentation is in 24 hours.',
        sender: 'customer',
        senderName: 'John Doe',
        createdAt: new Date(Date.now() - 43200000).toISOString(),
      },
    ],
  };
}

interface TicketDetailProps {
  ticketId: string;
}

export function TicketDetail({ ticketId }: TicketDetailProps) {
  const queryClient = useQueryClient();
  const [replyContent, setReplyContent] = React.useState('');
  const [isEditingDraft, setIsEditingDraft] = React.useState(false);

  const { data: ticket, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['ticket', ticketId],
    queryFn: () => fetchTicket(ticketId),
  });

  const updateMutation = useMutation({
    mutationFn: (data: { status?: TicketStatus; priority?: TicketPriority; queue?: TicketQueue }) =>
      updateTicket(ticketId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
    },
  });

  const messageMutation = useMutation({
    mutationFn: (content: string) =>
      createMessage({ ticketId, content, sender: 'agent' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
      setReplyContent('');
    },
  });

  const draftMutation = useMutation({
    mutationFn: () => generateDraftResponse(ticketId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
    },
  });

  const formatDate = (dateString: string) => {
    return format(new Date(dateString), 'MMM d, yyyy h:mm a');
  };

  const handleStatusChange = (status: string) => {
    updateMutation.mutate({ status: status as TicketStatus });
  };

  const handlePriorityChange = (priority: string) => {
    updateMutation.mutate({ priority: priority as TicketPriority });
  };

  const handleSendReply = () => {
    if (!replyContent.trim()) return;
    messageMutation.mutate(replyContent);
  };

  const handleApproveDraft = async () => {
    if (ticket?.aiAnalysis?.suggestedResponse) {
      await createMessage({
        ticketId,
        content: ticket.aiAnalysis.suggestedResponse,
        sender: 'agent',
      });
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
    }
  };

  const handleRejectDraft = async () => {
    // Reject and clear the draft
    console.log('Draft rejected');
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="text-slate-500">Loading ticket...</div>
      </div>
    );
  }

  if (isError || !ticket) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-4">
        <div className="text-red-600">Error loading ticket: {(error as Error).message}</div>
        <Link href="/tickets">
          <Button variant="outline">Back to Tickets</Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <Link href="/tickets">
            <Button variant="ghost" size="icon">
              <ArrowLeft className="h-4 w-4" />
            </Button>
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-semibold">{ticket.id}</h1>
              <Badge variant={ticket.status} className="capitalize">
                {ticket.status}
              </Badge>
              <Badge variant={ticket.priority} className="capitalize">
                {ticket.priority}
              </Badge>
            </div>
            <h2 className="text-lg text-slate-600 mt-1">{ticket.subject}</h2>
          </div>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => refetch()}>
            <RefreshCw className="h-4 w-4 mr-2" />
            Refresh
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Content - Conversation */}
        <div className="lg:col-span-2 space-y-6">
          {/* Messages */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <MessageSquare className="h-5 w-5" />
                Conversation
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {ticket.messages?.map((message) => (
                <div
                  key={message.id}
                  className={`flex gap-3 ${
                    message.sender === 'agent' ? 'flex-row-reverse' : ''
                  }`}
                >
                  <div
                    className={`w-8 h-8 rounded-full flex items-center justify-center ${
                      message.sender === 'customer'
                        ? 'bg-blue-100 text-blue-600'
                        : message.sender === 'ai'
                        ? 'bg-purple-100 text-purple-600'
                        : 'bg-emerald-100 text-emerald-600'
                    }`}
                  >
                    <User className="h-4 w-4" />
                  </div>
                  <div
                    className={`flex-1 max-w-[80%] ${
                      message.sender === 'agent' ? 'text-right' : ''
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-medium text-sm">{message.senderName}</span>
                      <span className="text-xs text-slate-500">
                        {formatDate(message.createdAt)}
                      </span>
                      {message.sender === 'ai' && (
                        <Badge variant="secondary" className="text-xs">
                          <Sparkles className="h-3 w-3 mr-1" />
                          AI
                        </Badge>
                      )}
                    </div>
                    <div
                      className={`p-3 rounded-lg text-sm ${
                        message.sender === 'agent'
                          ? 'bg-slate-100'
                          : 'bg-blue-50'
                      }`}
                    >
                      {message.content}
                    </div>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          {/* Reply Editor */}
          <Card>
            <CardHeader>
              <CardTitle>Reply</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <Textarea
                placeholder="Type your reply..."
                value={replyContent}
                onChange={(e) => setReplyContent(e.target.value)}
                className="min-h-[120px]"
              />
              <div className="flex justify-between items-center">
                <div className="text-sm text-slate-500">
                  {replyContent.length} characters
                </div>
                <div className="flex gap-2">
                  <Button variant="outline" onClick={() => draftMutation.mutate()}>
                    <Sparkles className="h-4 w-4 mr-2" />
                    Generate Draft
                  </Button>
                  <Button
                    onClick={handleSendReply}
                    disabled={!replyContent.trim() || messageMutation.isPending}
                  >
                    <Send className="h-4 w-4 mr-2" />
                    Send Reply
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Sidebar - Details & AI Analysis */}
        <div className="space-y-6">
          {/* Ticket Properties */}
          <Card>
            <CardHeader>
              <CardTitle>Details</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {/* Status */}
              <div>
                <label className="text-sm font-medium text-slate-600">Status</label>
                <Select
                  value={ticket.status}
                  onValueChange={handleStatusChange}
                  disabled={updateMutation.isPending}
                >
                  <SelectTrigger className="mt-1">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="open">Open</SelectItem>
                    <SelectItem value="pending">Pending</SelectItem>
                    <SelectItem value="resolved">Resolved</SelectItem>
                    <SelectItem value="closed">Closed</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              {/* Priority */}
              <div>
                <label className="text-sm font-medium text-slate-600">Priority</label>
                <Select
                  value={ticket.priority}
                  onValueChange={handlePriorityChange}
                  disabled={updateMutation.isPending}
                >
                  <SelectTrigger className="mt-1">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="low">Low</SelectItem>
                    <SelectItem value="medium">Medium</SelectItem>
                    <SelectItem value="high">High</SelectItem>
                    <SelectItem value="critical">Critical</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              {/* Queue */}
              <div>
                <label className="text-sm font-medium text-slate-600">Queue</label>
                <div className="mt-1">
                  <Badge variant="secondary" className="capitalize">
                    {ticket.queue}
                  </Badge>
                </div>
              </div>

              {/* Customer */}
              <div>
                <label className="text-sm font-medium text-slate-600">Customer</label>
                <div className="mt-1">
                  <div className="text-sm font-medium">{ticket.customerName}</div>
                  <div className="text-sm text-slate-500">{ticket.customerEmail}</div>
                </div>
              </div>

              {/* Dates */}
              <div className="pt-2 border-t">
                <div className="flex items-center gap-2 text-sm text-slate-500">
                  <Clock className="h-4 w-4" />
                  Created {formatDate(ticket.createdAt)}
                </div>
                <div className="flex items-center gap-2 text-sm text-slate-500 mt-1">
                  <Clock className="h-4 w-4" />
                  Updated {formatDate(ticket.updatedAt)}
                </div>
              </div>

              {/* Tags */}
              <div className="pt-2 border-t">
                <label className="text-sm font-medium text-slate-600">Tags</label>
                <div className="flex flex-wrap gap-1 mt-2">
                  {ticket.tags.map((tag) => (
                    <Badge key={tag} variant="secondary" className="text-xs">
                      <Tag className="h-3 w-3 mr-1" />
                      {tag}
                    </Badge>
                  ))}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* AI Analysis */}
          {ticket.aiAnalysis && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Sparkles className="h-5 w-5 text-purple-500" />
                  AI Analysis
                </CardTitle>
                <CardDescription>
                  Confidence: {(ticket.aiAnalysis.confidence * 100).toFixed(0)}%
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {/* Intent */}
                <div>
                  <label className="text-sm font-medium text-slate-600">Intent</label>
                  <div className="mt-1">
                    <Badge className="capitalize">{ticket.aiAnalysis.intent}</Badge>
                  </div>
                </div>

                {/* Sentiment */}
                <div>
                  <label className="text-sm font-medium text-slate-600">Sentiment</label>
                  <div className="mt-1">
                    <Badge
                      variant={
                        ticket.aiAnalysis.sentiment === 'positive'
                          ? 'success'
                          : ticket.aiAnalysis.sentiment === 'negative'
                          ? 'destructive'
                          : 'secondary'
                      }
                      className="capitalize"
                    >
                      {ticket.aiAnalysis.sentiment}
                    </Badge>
                  </div>
                </div>

                {/* Summary */}
                <div>
                  <label className="text-sm font-medium text-slate-600">Summary</label>
                  <p className="text-sm text-slate-600 mt-1">{ticket.aiAnalysis.summary}</p>
                </div>

                {/* Suggested Response */}
                {ticket.aiAnalysis.suggestedResponse && (
                  <div className="pt-4 border-t">
                    <label className="text-sm font-medium text-slate-600 mb-2 block">
                      Suggested Response
                    </label>
                    <DraftReview
                      ticketId={ticketId}
                      suggestedResponse={ticket.aiAnalysis.suggestedResponse}
                      onApprove={handleApproveDraft}
                      onReject={handleRejectDraft}
                    />
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
