/**
 * Draft Review Component
 * HITL (Human-in-the-Loop) workflow for reviewing AI-generated drafts
 */

'use client';

import * as React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  CheckCircle,
  XCircle,
  Edit,
  Sparkles,
  Copy,
  Check,
  RotateCcw,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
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
  approveDraft,
  rejectDraft,
  submitEditedDraft,
} from '@/lib/api';

interface DraftReviewProps {
  ticketId: string;
  suggestedResponse: string;
  onApprove?: () => void;
  onReject?: () => void;
  onEdit?: (editedContent: string) => void;
}

export function DraftReview({
  ticketId,
  suggestedResponse,
  onApprove,
  onReject,
  onEdit,
}: DraftReviewProps) {
  const queryClient = useQueryClient();
  const [isEditing, setIsEditing] = React.useState(false);
  const [editedContent, setEditedContent] = React.useState(suggestedResponse);
  const [copied, setCopied] = React.useState(false);

  const approveMutation = useMutation({
    mutationFn: () => approveDraft(ticketId, 'draft-1'),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
      onApprove?.();
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (reason?: string) => rejectDraft(ticketId, 'draft-1', reason),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
      onReject?.();
    },
  });

  const editMutation = useMutation({
    mutationFn: (content: string) =>
      submitEditedDraft(ticketId, 'draft-1', content),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
      setIsEditing(false);
      onEdit?.(editedContent);
    },
  });

  const handleCopy = async () => {
    await navigator.clipboard.writeText(editedContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleApprove = () => {
    approveMutation.mutate();
  };

  const handleReject = () => {
    rejectMutation.mutate(undefined);
  };

  const handleSaveEdit = () => {
    editMutation.mutate(editedContent);
  };

  const handleCancelEdit = () => {
    setEditedContent(suggestedResponse);
    setIsEditing(false);
  };

  return (
    <div className="space-y-4">
      {/* Draft Status Badge */}
      <div className="flex items-center gap-2">
        <Badge variant="warning" className="gap-1">
          <Sparkles className="h-3 w-3" />
          AI Draft
        </Badge>
        <span className="text-xs text-slate-500">Requires review</span>
      </div>

      {/* Draft Content */}
      {isEditing ? (
        <div className="space-y-3">
          <Textarea
            value={editedContent}
            onChange={(e) => setEditedContent(e.target.value)}
            className="min-h-[150px]"
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={handleCancelEdit}>
              Cancel
            </Button>
            <Button
              size="sm"
              onClick={handleSaveEdit}
              disabled={editMutation.isPending || !editedContent.trim()}
            >
              Save Changes
            </Button>
          </div>
        </div>
      ) : (
        <div className="relative">
          <div className="p-3 bg-slate-50 rounded-lg text-sm text-slate-700 whitespace-pre-wrap">
            {editedContent}
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="absolute top-2 right-2 h-8 w-8"
            onClick={handleCopy}
            title="Copy to clipboard"
          >
            {copied ? (
              <Check className="h-4 w-4 text-emerald-500" />
            ) : (
              <Copy className="h-4 w-4" />
            )}
          </Button>
        </div>
      )}

      {/* Action Buttons */}
      {!isEditing && (
        <div className="flex gap-2 pt-2">
          <Button
            variant="success"
            size="sm"
            onClick={handleApprove}
            disabled={approveMutation.isPending}
            className="flex-1"
          >
            <CheckCircle className="h-4 w-4 mr-1" />
            Approve & Send
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setIsEditing(true)}
            disabled={approveMutation.isPending}
            className="flex-1"
          >
            <Edit className="h-4 w-4 mr-1" />
            Edit
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={handleReject}
            disabled={approveMutation.isPending}
            className="text-red-600 hover:text-red-700 hover:bg-red-50"
          >
            <XCircle className="h-4 w-4" />
          </Button>
        </div>
      )}

      {/* Loading State */}
      {(approveMutation.isPending || editMutation.isPending) && (
        <div className="text-center py-2">
          <div className="inline-flex items-center gap-2 text-sm text-slate-500">
            <RotateCcw className="h-4 w-4 animate-spin" />
            Processing...
          </div>
        </div>
      )}
    </div>
  );
}

/**
 * Draft Review Modal Component
 * For batch reviewing multiple drafts
 */
interface DraftListItem {
  ticketId: string;
  draftId: string;
  subject: string;
  customerName: string;
  suggestedResponse: string;
  priority: string;
}

interface DraftReviewModalProps {
  drafts: DraftListItem[];
  onClose: () => void;
  onApprove: (ticketId: string) => void;
  onReject: (ticketId: string) => void;
}

export function DraftReviewModal({
  drafts,
  onClose,
  onApprove,
  onReject,
}: DraftReviewModalProps) {
  const [currentIndex, setCurrentIndex] = React.useState(0);
  const currentDraft = drafts[currentIndex];

  const handleApprove = () => {
    onApprove(currentDraft.ticketId);
    if (currentIndex < drafts.length - 1) {
      setCurrentIndex(currentIndex + 1);
    } else {
      onClose();
    }
  };

  const handleReject = () => {
    onReject(currentDraft.ticketId);
    if (currentIndex < drafts.length - 1) {
      setCurrentIndex(currentIndex + 1);
    } else {
      onClose();
    }
  };

  const handleSkip = () => {
    if (currentIndex < drafts.length - 1) {
      setCurrentIndex(currentIndex + 1);
    } else {
      onClose();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <Card className="w-full max-w-2xl m-4 max-h-[90vh] overflow-auto">
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-purple-500" />
              Review AI Draft
            </CardTitle>
            <div className="text-sm text-slate-500">
              {currentIndex + 1} of {drafts.length}
            </div>
          </div>
          <CardDescription>
            Draft {currentIndex + 1}: {currentDraft.subject}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Draft Info */}
          <div className="flex items-center gap-4 p-3 bg-slate-50 rounded-lg">
            <div className="flex-1">
              <div className="font-medium">{currentDraft.customerName}</div>
              <Badge
                variant={
                  currentDraft.priority === 'critical'
                    ? 'destructive'
                    : currentDraft.priority === 'high'
                    ? 'warning'
                    : 'secondary'
                }
                className="mt-1"
              >
                {currentDraft.priority}
              </Badge>
            </div>
          </div>

          {/* Suggested Response */}
          <div>
            <label className="text-sm font-medium text-slate-600 mb-2 block">
              Suggested Response
            </label>
            <div className="p-3 bg-slate-50 rounded-lg text-sm whitespace-pre-wrap">
              {currentDraft.suggestedResponse}
            </div>
          </div>

          {/* Actions */}
          <div className="flex gap-2 pt-4 border-t">
            <Button
              variant="success"
              size="sm"
              onClick={handleApprove}
              className="flex-1"
            >
              <CheckCircle className="h-4 w-4 mr-1" />
              Approve
            </Button>
            <Button variant="outline" size="sm" onClick={handleSkip} className="flex-1">
              Skip
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleReject}
              className="text-red-600"
            >
              <XCircle className="h-4 w-4" />
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
