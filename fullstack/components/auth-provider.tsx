"use client";

import { authClient } from "@/lib/auth-client";
import type { ReactNode } from "react";

interface AuthProviderProps {
  children: ReactNode;
}

/**
 * Auth provider component that initializes Better Auth client.
 * Wrap your app with this component to enable authentication.
 */
export function AuthProvider({ children }: AuthProviderProps) {
  return <>{children}</>;
}
