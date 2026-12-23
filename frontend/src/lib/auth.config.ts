import type { NextAuthConfig } from "next-auth";

/**
 * Edge-safe Auth.js configuration for middleware.
 * Must not call internal backend services because Vercel service bindings
 * only resolve at runtime inside server functions, not in middleware.
 */
export const authConfig = {
  trustHost: true,
  session: { strategy: "jwt" },
  pages: {
    signIn: "/login",
  },
  providers: [],
} satisfies NextAuthConfig;
