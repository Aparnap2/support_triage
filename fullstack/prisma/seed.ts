/**
 * Prisma Database Seed Script
 *
 * Populates the database with sample data for development and testing.
 * Run with: npx prisma db seed
 */

import { PrismaClient } from "../lib/generated/prisma";
import { PrismaPg } from "@prisma/adapter-pg";
import { Pool } from "pg";
import {
  UserRole,
  TicketStatus,
  TicketPriority,
  TicketSource,
  DraftStatus,
  EventType,
} from "../lib/generated/prisma";

const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
});

const prisma = new PrismaClient({
  adapter: new PrismaPg(pool),
  log: ["info", "warn", "error"],
});

// ============================================
// SAMPLE USERS
// ============================================

const users = [
  {
    id: "admin-001",
    email: "admin@support-triage.local",
    name: "System Administrator",
    role: UserRole.ADMIN,
    image: "https://api.dicebear.com/7.x/avataaars/svg?seed=admin",
  },
  {
    id: "supervisor-001",
    email: "supervisor@support-triage.local",
    name: "Sarah Mitchell",
    role: UserRole.SUPERVISOR,
    image: "https://api.dicebear.com/7.x/avataaars/svg?seed=sarah",
  },
  {
    id: "agent-001",
    email: "john.doe@support-triage.local",
    name: "John Doe",
    role: UserRole.AGENT,
    image: "https://api.dicebear.com/7.x/avataaars/svg?seed=john",
  },
  {
    id: "agent-002",
    email: "jane.smith@support-triage.local",
    name: "Jane Smith",
    role: UserRole.AGENT,
    image: "https://api.dicebear.com/7.x/avataaars/svg?seed=jane",
  },
  {
    id: "agent-003",
    email: "mike.johnson@support-triage.local",
    name: "Mike Johnson",
    role: UserRole.AGENT,
    image: "https://api.dicebear.com/7.x/avataaars/svg?seed=mike",
  },
  {
    id: "agent-004",
    email: "emily.chen@support-triage.local",
    name: "Emily Chen",
    role: UserRole.AGENT,
    image: "https://api.dicebear.com/7.x/avataaars/svg?seed=emily",
  },
];

// ============================================
// SAMPLE QUEUES
// ============================================

const queues = [
  {
    id: "queue-billing",
    name: "Billing",
    description: "Handles billing inquiries, refunds, and payment issues",
    intentFilter: ["billing", "refund", "payment", "invoice", "subscription"],
    minPriority: 0,
  },
  {
    id: "queue-engineering",
    name: "Engineering",
    description: "Technical support for bugs, outages, and feature requests",
    intentFilter: ["bug", "outage", "technical", "feature-request", "api"],
    minPriority: 0,
  },
  {
    id: "queue-account-support",
    name: "Account Support",
    description: "Account management, password resets, and access issues",
    intentFilter: ["account", "password", "login", "access", "security"],
    minPriority: 0,
  },
  {
    id: "queue-product",
    name: "Product",
    description: "Product inquiries, how-to questions, and feature feedback",
    intentFilter: ["product-info", "how-to", "feature-feedback", "compatibility"],
    minPriority: 0,
  },
  {
    id: "queue-general",
    name: "General",
    description: "General inquiries and unclassified tickets",
    intentFilter: [],
    minPriority: 0,
  },
];

// ============================================
// SLA CONFIGURATIONS
// ============================================

const slaConfigs = [
  {
    id: "sla-low",
    name: "SLA Low Priority",
    priority: TicketPriority.LOW,
    responseHours: 24,
    resolutionHours: 72,
  },
  {
    id: "sla-medium",
    name: "SLA Medium Priority",
    priority: TicketPriority.MEDIUM,
    responseHours: 8,
    resolutionHours: 48,
  },
  {
    id: "sla-high",
    name: "SLA High Priority",
    priority: TicketPriority.HIGH,
    responseHours: 4,
    resolutionHours: 24,
  },
  {
    id: "sla-urgent",
    name: "SLA Urgent Priority",
    priority: TicketPriority.URGENT,
    responseHours: 1,
    resolutionHours: 8,
  },
];

// ============================================
// SAMPLE TICKETS WITH VARIOUS SCENARIOS
// ============================================

const now = new Date();

function hoursAgo(hours: number): Date {
  const date = new Date(now);
  date.setHours(date.getHours() - hours);
  return date;
}

function minutesAgo(minutes: number): Date {
  const date = new Date(now);
  date.setMinutes(date.getMinutes() - minutes);
  return date;
}

const tickets = [
  // High priority billing issue
  {
    externalId: "FD-10001",
    source: TicketSource.EMAIL,
    status: TicketStatus.OPEN,
    priority: TicketPriority.HIGH,
    subject: "URGENT: Double charged for subscription renewal",
    description: "I was charged twice for my annual subscription renewal today. Both charges show on my credit card statement. This needs to be refunded immediately as this is a significant amount.",
    customerEmail: "angry.customer@example.com",
    customerName: "Robert Wilson",
    intent: "billing",
    intentConfidence: 0.95,
    sentiment: "negative",
    sentimentScore: 0.15,
    priorityScore: 85,
    assignedToId: "agent-001",
    queueId: "queue-billing",
    isEscalated: false,
    createdAt: hoursAgo(2),
    firstResponseAt: minutesAgo(90),
    slaDueAt: hoursAgo(1),
    slaBreached: false,
  },
  // Bug report - technical
  {
    externalId: "FD-10002",
    source: TicketSource.WEB_FORM,
    status: TicketStatus.NEW,
    priority: TicketPriority.MEDIUM,
    subject: "API returns 500 error when uploading files larger than 10MB",
    description: "When trying to upload files larger than 10MB through the API, we receive a 500 Internal Server Error. Files under 10MB work fine. This is blocking our integration.",
    customerEmail: "developer@techcorp.io",
    customerName: "Alex Thompson",
    intent: "bug",
    intentConfidence: 0.92,
    sentiment: "neutral",
    sentimentScore: 0.50,
    priorityScore: 65,
    assignedToId: null,
    queueId: "queue-engineering",
    isEscalated: false,
    createdAt: hoursAgo(4),
    slaDueAt: hoursAgo(2),
    slaBreached: false,
  },
  // Account access issue
  {
    externalId: "FD-10003",
    source: TicketSource.EMAIL,
    status: TicketStatus.PENDING,
    priority: TicketPriority.HIGH,
    subject: "Cannot access my account after password reset",
    description: "I reset my password yesterday but still cannot log in. I keep getting 'Invalid credentials' error. I've tried resetting multiple times.",
    customerEmail: "lisa.park@gmail.com",
    customerName: "Lisa Park",
    intent: "account",
    intentConfidence: 0.88,
    sentiment: "negative",
    sentimentScore: 0.35,
    priorityScore: 72,
    assignedToId: "agent-002",
    queueId: "queue-account-support",
    isEscalated: false,
    createdAt: hoursAgo(8),
    firstResponseAt: hoursAgo(6),
    slaDueAt: hoursAgo(4),
    slaBreached: false,
  },
  // Product inquiry
  {
    externalId: "FD-10004",
    source: TicketSource.SLACK,
    status: TicketStatus.OPEN,
    priority: TicketPriority.LOW,
    subject: "Question about enterprise plan features",
    description: "Hi, I'm interested in your enterprise plan. Can you tell me if it supports SSO with Okta? Also wondering about the user limit and custom integrations.",
    customerEmail: "procurement@startupxyz.com",
    customerName: "David Chen",
    intent: "product-info",
    intentConfidence: 0.85,
    sentiment: "positive",
    sentimentScore: 0.75,
    priorityScore: 25,
    assignedToId: "agent-003",
    queueId: "queue-product",
    isEscalated: false,
    createdAt: hoursAgo(12),
    firstResponseAt: hoursAgo(10),
    slaDueAt: hoursAgo(4),
    slaBreached: false,
  },
  // Refund request - billing
  {
    externalId: "FD-10005",
    source: TicketSource.FRESHDESK,
    status: TicketStatus.NEW,
    priority: TicketPriority.MEDIUM,
    subject: "Requesting refund for annual subscription",
    description: "I want to cancel my annual subscription and request a prorated refund. I only used the service for 2 months out of 12.",
    customerEmail: "maria.garcia@yahoo.com",
    customerName: "Maria Garcia",
    intent: "refund",
    intentConfidence: 0.91,
    sentiment: "neutral",
    sentimentScore: 0.45,
    priorityScore: 55,
    assignedToId: null,
    queueId: "queue-billing",
    isEscalated: false,
    createdAt: hoursAgo(6),
    slaDueAt: hoursAgo(2),
    slaBreached: false,
  },
  // Outage report
  {
    externalId: "FD-10006",
    source: TicketSource.API,
    status: TicketStatus.ESCALATED,
    priority: TicketPriority.URGENT,
    subject: "CRITICAL: All API endpoints returning 503 Service Unavailable",
    description: "Since 2 hours ago, all API endpoints are returning 503 Service Unavailable. Our entire production system is down. This is a P0 incident. Please escalate immediately.",
    customerEmail: "ops@enterprise-client.com",
    customerName: "James Wilson",
    intent: "outage",
    intentConfidence: 0.98,
    sentiment: "negative",
    sentimentScore: 0.1,
    priorityScore: 98,
    assignedToId: "agent-004",
    queueId: "queue-engineering",
    isEscalated: true,
    createdAt: hoursAgo(3),
    firstResponseAt: minutesAgo(150),
    slaDueAt: hoursAgo(2),
    slaBreached: true,
  },
  // Feature request
  {
    externalId: "FD-10007",
    source: TicketSource.WEB_FORM,
    status: TicketStatus.OPEN,
    priority: TicketPriority.LOW,
    subject: "Feature request: Dark mode for dashboard",
    description: "Would love to see a dark mode option for the dashboard. Working late at night with bright screens is straining on the eyes.",
    customerEmail: "nightowl@email.com",
    customerName: "Chris Anderson",
    intent: "feature-request",
    intentConfidence: 0.89,
    sentiment: "positive",
    sentimentScore: 0.7,
    priorityScore: 20,
    assignedToId: "agent-001",
    queueId: "queue-product",
    isEscalated: false,
    createdAt: hoursAgo(24),
    firstResponseAt: hoursAgo(20),
    slaDueAt: hoursAgo(8),
    slaBreached: false,
  },
  // Payment issue
  {
    externalId: "FD-10008",
    source: TicketSource.EMAIL,
    status: TicketStatus.RESOLVED,
    priority: TicketPriority.MEDIUM,
    subject: "Invoice #INV-2024-1234 shows wrong amount",
    description: "The invoice we received shows $599 but our contract states $499 annually. Please correct this.",
    customerEmail: "accounts@smallbiz.net",
    customerName: "Patricia Lee",
    intent: "billing",
    intentConfidence: 0.87,
    sentiment: "neutral",
    sentimentScore: 0.55,
    priorityScore: 50,
    assignedToId: "agent-002",
    queueId: "queue-billing",
    isEscalated: false,
    createdAt: hoursAgo(48),
    firstResponseAt: hoursAgo(46),
    resolvedAt: hoursAgo(24),
    slaDueAt: hoursAgo(40),
    slaBreached: false,
  },
  // Security concern
  {
    externalId: "FD-10009",
    source: TicketSource.EMAIL,
    status: TicketStatus.OPEN,
    priority: TicketPriority.URGENT,
    subject: "Suspicious login from unknown IP address",
    description: "I received an email about a login from Russia. I did not attempt to log in from there. Please secure my account immediately.",
    customerEmail: "worried.user@email.com",
    customerName: "Kevin Brown",
    intent: "security",
    intentConfidence: 0.96,
    sentiment: "negative",
    sentimentScore: 0.2,
    priorityScore: 90,
    assignedToId: "agent-003",
    queueId: "queue-account-support",
    isEscalated: true,
    createdAt: minutesAgo(30),
    firstResponseAt: minutesAgo(20),
    slaDueAt: minutesAgo(20),
    slaBreached: false,
  },
  // How-to question
  {
    externalId: "FD-10010",
    source: TicketSource.SLACK,
    status: TicketStatus.PENDING,
    priority: TicketPriority.LOW,
    subject: "How to export data to CSV?",
    description: "I need to export all my transaction data to a CSV file for our monthly report. Is this possible?",
    customerEmail: "accountant@company.com",
    customerName: "Susan Taylor",
    intent: "how-to",
    intentConfidence: 0.93,
    sentiment: "neutral",
    sentimentScore: 0.6,
    priorityScore: 15,
    assignedToId: "agent-004",
    queueId: "queue-product",
    isEscalated: false,
    createdAt: hoursAgo(18),
    firstResponseAt: hoursAgo(16),
    slaDueAt: hoursAgo(6),
    slaBreached: false,
  },
];

// ============================================
// CONVERSATION ENTRIES
// ============================================

const conversationEntries = [
  // Ticket 1 conversations
  {
    ticketId: null, // Will be set dynamically
    author: "customer",
    content: "I was charged twice for my annual subscription renewal today. Both charges show on my credit card statement. This needs to be refunded immediately as this is a significant amount.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "I'm sorry to hear about the duplicate charges. I can see both transactions on your account. Let me process a refund for one of the charges right away. Can you confirm the last 4 digits of the card used?",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "customer",
    content: "Sure, it's Mastercard ending in 4242. Please hurry, this is affecting my credit limit.",
    isInternal: false,
  },
  // Ticket 2 conversations
  {
    ticketId: null,
    author: "customer",
    content: "When trying to upload files larger than 10MB through the API, we receive a 500 Internal Server Error. Files under 10MB work fine. This is blocking our integration. Here's the request: POST /api/v2/files/upload",
    isInternal: false,
  },
  // Ticket 3 conversations
  {
    ticketId: null,
    author: "customer",
    content: "I reset my password yesterday but still cannot log in. I keep getting 'Invalid credentials' error. I've tried resetting multiple times.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "I can see your account. It looks like your account was locked due to multiple failed login attempts. I've unlocked it now. Please try resetting your password one more time and let me know if it works.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "customer",
    content: "I reset it again but still getting the same error. This is frustrating!",
    isInternal: false,
  },
  // Ticket 4 conversations
  {
    ticketId: null,
    author: "customer",
    content: "Hi, I'm interested in your enterprise plan. Can you tell me if it supports SSO with Okta? Also wondering about the user limit and custom integrations.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "Great question! Yes, our Enterprise plan includes SSO support with Okta, as well as SAML 2.0, and Azure AD. For user limits, we offer 500 users included with the base price, and additional users at $10/month each. Custom integrations are available through our API with dedicated support.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "customer",
    content: "That sounds perfect. Can you send me a quote for 100 users?",
    isInternal: false,
  },
  // Ticket 5 conversations
  {
    ticketId: null,
    author: "customer",
    content: "I want to cancel my annual subscription and request a prorated refund. I only used the service for 2 months out of 12.",
    isInternal: false,
  },
  // Ticket 6 conversations - Outage
  {
    ticketId: null,
    author: "customer",
    content: "Since 2 hours ago, all API endpoints are returning 503 Service Unavailable. Our entire production system is down. This is a P0 incident. Please escalate immediately.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "I'm escalating this to our engineering team immediately. We've identified the issue - it's related to our database cluster. Our engineers are working on a fix. I'll provide updates every 30 minutes.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "UPDATE: Engineering has deployed a fix. Please try your requests again and let us know if you're still experiencing issues.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "customer",
    content: "Still getting 503 errors. This is critical!",
    isInternal: false,
  },
  // Ticket 7 conversations
  {
    ticketId: null,
    author: "customer",
    content: "Would love to see a dark mode option for the dashboard. Working late at night with bright screens is straining on the eyes.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "Thanks for the feedback! I've logged this as a feature request with our product team. Dark mode is actually on our roadmap for Q3. I'll make sure to add your vote for it!",
    isInternal: false,
  },
  // Ticket 8 conversations
  {
    ticketId: null,
    author: "customer",
    content: "The invoice we received shows $599 but our contract states $499 annually. Please correct this.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "You're absolutely right. I've corrected the invoice and issued a credit for $100 to your account. The updated invoice has been emailed to you.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "customer",
    content: "Thank you for the quick resolution!",
    isInternal: false,
  },
  // Ticket 9 conversations
  {
    ticketId: null,
    author: "customer",
    content: "I received an email about a login from Russia. I did not attempt to log in from there. Please secure my account immediately.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "I've immediately secured your account - all active sessions have been terminated and I've reset your password. I've also enabled additional security features. Please check your email for instructions on how to create a new secure password.",
    isInternal: false,
  },
  // Ticket 10 conversations
  {
    ticketId: null,
    author: "customer",
    content: "I need to export all my transaction data to a CSV file for our monthly report. Is this possible?",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "agent",
    content: "Yes! You can export your transaction data by going to Settings > Data & Reports > Export. Choose 'Transactions' as the data type, select your date range, and click 'Export as CSV'. The file will be ready in a few minutes.",
    isInternal: false,
  },
  {
    ticketId: null,
    author: "customer",
    content: "I don't see that option in my settings. I might not have the right permissions.",
    isInternal: false,
  },
];

// ============================================
// DRAFT REPLIES (HITL Workflow Testing)
// ============================================

const draftReplies = [
  {
    ticketId: null,
    authorId: "agent-001", // Simulating AI agent as user
    content: "Thank you for reaching out about this billing issue. I've reviewed your account and can see both transactions. I'll process a refund for the duplicate charge immediately. The refund should appear on your statement within 3-5 business days.\n\nIs there anything else I can help you with today?",
    confidence: 0.92,
    status: DraftStatus.PENDING,
    editedContent: null,
    rejectionReason: null,
    reviewedById: null,
    reviewedAt: null,
    sentAt: null,
    action: null,
  },
  {
    ticketId: null,
    authorId: "agent-001",
    content: "Thank you for reporting this API issue. Our engineering team is currently investigating the file upload limit problem. In the meantime, you can split larger files into chunks or use our signed URL upload method which supports files up to 5GB. Would you like me to send you the documentation for chunked uploads?",
    confidence: 0.88,
    status: DraftStatus.PENDING,
    editedContent: null,
    rejectionReason: null,
    reviewedById: null,
    reviewedAt: null,
    sentAt: null,
    action: null,
  },
  {
    ticketId: null,
    authorId: "agent-002",
    content: "I understand how frustrating this must be. I've checked your account thoroughly and can see that there was a temporary sync issue between our systems. I've resolved this now and your account should be working. Please try logging in again with your new password.",
    confidence: 0.85,
    status: DraftStatus.PENDING,
    editedContent: null,
    rejectionReason: null,
    reviewedById: null,
    reviewedAt: null,
    sentAt: null,
    action: null,
  },
  {
    ticketId: null,
    authorId: "agent-001",
    content: "Thank you for your interest in our Enterprise plan! Yes, we fully support Okta SSO along with other major providers. Our Enterprise plan includes:\n\n- Unlimited users\n- Okta, Azure AD, and SAML 2.0 SSO\n- Custom integrations with dedicated API support\n- 99.99% SLA\n- 24/7 priority support\n\nI'd be happy to schedule a demo and provide a custom quote. What time works best for you?",
    confidence: 0.94,
    status: DraftStatus.APPROVED,
    editedContent: null,
    rejectionReason: null,
    reviewedById: "supervisor-001",
    reviewedAt: hoursAgo(8),
    sentAt: null,
    action: null,
  },
  {
    ticketId: null,
    authorId: "agent-002",
    content: "I can help you with your refund request. According to our terms, annual subscriptions are eligible for a prorated refund within the first 30 days. Since you've been with us for 2 months, I can process a refund for the remaining 10 months. This will be credited back to your original payment method within 5-7 business days. Would you like me to proceed?",
    confidence: 0.90,
    status: DraftStatus.PENDING,
    editedContent: null,
    rejectionReason: null,
    reviewedById: null,
    reviewedAt: null,
    sentAt: null,
    action: null,
  },
  {
    ticketId: null,
    authorId: "agent-004",
    content: "I completely understand the urgency of this situation. Our engineering team has identified the root cause and is implementing a fix now. This appears to be a database connectivity issue affecting all API services. Estimated recovery time is 30-45 minutes. I've opened an incident and will keep you updated.",
    confidence: 0.95,
    status: DraftStatus.APPROVED,
    editedContent: "I completely understand the urgency of this P0 situation. Our engineering team has identified the root cause and is implementing an emergency fix now. This is a critical database connectivity issue affecting all API services. ETA for full recovery is 30-45 minutes. Our incident response team is engaged and I'll provide updates every 15 minutes.",
    rejectionReason: null,
    reviewedById: "supervisor-001",
    reviewedAt: minutesAgo(120),
    sentAt: null,
    action: null,
  },
  {
    ticketId: null,
    authorId: "agent-001",
    content: "Great suggestion! I've logged this as an official feature request in our product backlog. Dark mode is something many users have asked for, and our team is currently researching the best implementation. I'll make sure your feedback is included when they start development.",
    confidence: 0.91,
    status: DraftStatus.REJECTED,
    editedContent: null,
    rejectionReason: "Already approved in roadmap, no need to send confirmation",
    reviewedById: "supervisor-001",
    reviewedAt: hoursAgo(12),
    sentAt: null,
    action: null,
  },
  {
    ticketId: null,
    authorId: "agent-002",
    content: "You're absolutely right about the invoice amount. I've corrected this immediately and issued a $100 credit to your account. The revised invoice #INV-2024-1234-R has been emailed to your billing department. Again, I apologize for the error.",
    confidence: 0.96,
    status: DraftStatus.APPROVED,
    editedContent: null,
    rejectionReason: null,
    reviewedById: null,
    reviewedAt: null,
    sentAt: hoursAgo(25),
    action: "sent",
  },
  {
    ticketId: null,
    authorId: "agent-003",
    content: "Your account security is our top priority. I've taken the following actions:\n1. Terminated all active sessions\n2. Reset your password (you'll receive an email)\n3. Enabled two-factor authentication\n4. Added extra verification for any future logins from new locations\n\nPlease check your email for instructions on setting a new secure password.",
    confidence: 0.97,
    status: DraftStatus.APPROVED,
    editedContent: null,
    rejectionReason: null,
    reviewedById: "supervisor-001",
    reviewedAt: minutesAgo(15),
    sentAt: minutesAgo(10),
    action: "sent",
  },
  {
    ticketId: null,
    authorId: "agent-004",
    content: "I can definitely help you with that export. The feature is available in Settings > Reports > Data Export. If you don't see it, your account role may not have export permissions. I can temporarily upgrade your permissions for 24 hours so you can complete this export. Would you like me to do that?",
    confidence: 0.87,
    status: DraftStatus.PENDING,
    editedContent: null,
    rejectionReason: null,
    reviewedById: null,
    reviewedAt: null,
    sentAt: null,
    action: null,
  },
];

// ============================================
// TICKET EVENTS
// ============================================

const ticketEvents = [
  {
    ticketId: null,
    userId: null,
    eventType: EventType.CREATED,
    description: "Ticket created via email",
    metadata: { source: "email", importRule: "default" },
  },
  {
    ticketId: null,
    userId: "agent-001",
    eventType: EventType.AI_ANALYSIS_COMPLETE,
    description: "AI analysis completed",
    metadata: { intent: "billing", sentiment: "negative", confidence: 0.95 },
  },
  {
    ticketId: null,
    userId: "agent-001",
    eventType: EventType.ASSIGNED,
    description: "Ticket assigned to John Doe",
    metadata: { assignedTo: "agent-001" },
  },
];

// ============================================
// MAIN SEED FUNCTION
// ============================================

async function main() {
  console.log("Starting database seed...\n");

  // Clean existing data (in reverse order of dependencies)
  console.log("Cleaning existing data...");

  await prisma.draftReply.deleteMany();
  await prisma.ticketEvent.deleteMany();
  await prisma.conversationEntry.deleteMany();
  await prisma.ticket.deleteMany();
  await prisma.slaConfig.deleteMany();
  await prisma.queue.deleteMany();
  await prisma.user.deleteMany();

  console.log("Existing data cleaned.\n");

  // Create users
  console.log("Creating users...");
  const createdUsers = await Promise.all(
    users.map((user) =>
      prisma.user.create({
        data: user,
      })
    )
  );
  console.log(`Created ${createdUsers.length} users.\n`);

  // Create queues
  console.log("Creating queues...");
  const createdQueues = await Promise.all(
    queues.map((queue) =>
      prisma.queue.create({
        data: queue,
      })
    )
  );
  console.log(`Created ${createdQueues.length} queues.\n`);

  // Create SLA configurations
  console.log("Creating SLA configurations...");
  const createdSlaConfigs = await Promise.all(
    slaConfigs.map((sla) =>
      prisma.slaConfig.create({
        data: sla,
      })
    )
  );
  console.log(`Created ${createdSlaConfigs.length} SLA configurations.\n`);

  // Create tickets
  console.log("Creating tickets...");
  const createdTickets = await Promise.all(
    tickets.map((ticket) =>
      prisma.ticket.create({
        data: ticket,
      })
    )
  );
  console.log(`Created ${createdTickets.length} tickets.\n`);

  // Create conversation entries for each ticket
  console.log("Creating conversation entries...");
  const conversationPerTicket = 3;
  for (let i = 0; i < createdTickets.length; i++) {
    const ticket = createdTickets[i];
    const startIndex = i * conversationPerTicket;
    const endIndex = startIndex + conversationPerTicket;
    const ticketConversations = conversationEntries.slice(startIndex, endIndex);

    for (const entry of ticketConversations) {
      await prisma.conversationEntry.create({
        data: {
          ...entry,
          ticketId: ticket.id,
        },
      });
    }
  }
  console.log(`Created ${conversationEntries.length} conversation entries.\n`);

  // Create draft replies for some tickets
  console.log("Creating draft replies...");
  const draftReplyTickets = createdTickets.slice(0, draftReplies.length);
  const createdDraftReplies = await Promise.all(
    draftReplies.map((draft, index) =>
      prisma.draftReply.create({
        data: {
          ...draft,
          ticketId: draftReplyTickets[index]?.id || createdTickets[0].id,
        },
      })
    )
  );
  console.log(`Created ${createdDraftReplies.length} draft replies.\n`);

  // Create sample ticket events
  console.log("Creating ticket events...");
  for (const ticket of createdTickets.slice(0, 3)) {
    for (const event of ticketEvents) {
      await prisma.ticketEvent.create({
        data: {
          ...event,
          ticketId: ticket.id,
        },
      });
    }
  }
  console.log(`Created ${ticketEvents.length * 3} ticket events.\n`);

  // Summary
  console.log("=".repeat(50));
  console.log("SEED COMPLETED SUCCESSFULLY");
  console.log("=".repeat(50));
  console.log("\nCreated entities:");
  console.log(`  - Users: ${createdUsers.length}`);
  console.log(`  - Queues: ${createdQueues.length}`);
  console.log(`  - SLA Configs: ${createdSlaConfigs.length}`);
  console.log(`  - Tickets: ${createdTickets.length}`);
  console.log(`  - Conversation Entries: ${conversationEntries.length}`);
  console.log(`  - Draft Replies: ${createdDraftReplies.length}`);
  console.log(`  - Ticket Events: ${ticketEvents.length * 3}`);
  console.log("\nSample users created:");
  createdUsers.forEach((user) => {
    console.log(`  - ${user.email} (${user.role})`);
  });
  console.log("\nSample queues created:");
  createdQueues.forEach((queue) => {
    console.log(`  - ${queue.name}`);
  });
  console.log("\nYou can now run: npx prisma studio");
}

main()
  .catch((e) => {
    console.error("Seed failed:", e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
