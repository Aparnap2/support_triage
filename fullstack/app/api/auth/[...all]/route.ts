import { auth } from "@/lib/auth";
import { NextRequest } from "next/server";

// Better Auth API route handler for Next.js App Router
// Handles all auth endpoints: /api/auth/sign-in, /api/auth/sign-out, /api/auth/session, etc.

// Force dynamic rendering to avoid Prisma initialization at build time
export const dynamic = "force-dynamic";

export const GET = auth.handler;
export const POST = auth.handler;
