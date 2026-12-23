import NextAuth from "next-auth";
import Credentials from "next-auth/providers/credentials";
import Google from "next-auth/providers/google";
import { z } from "zod";

const INTERNAL_API =
  process.env.INTERNAL_BACKEND_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const credentialsSchema = z.object({
  email: z.string().email(),
  password: z.string().min(1),
});

interface FastApiAuthResponse {
  access_token: string;
  refresh_token: string;
  user: {
    id: string;
    email: string;
    full_name: string;
    auth_provider: string;
  };
}

function getTokenExpiryMs(jwtToken: string): number {
  try {
    const parts = jwtToken.split(".");
    if (parts.length !== 3) return 0;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const payload = JSON.parse(atob(padded)) as { exp?: number };
    return (payload.exp ?? 0) * 1000;
  } catch {
    return 0;
  }
}

async function refreshBackendToken(refreshToken: string): Promise<FastApiAuthResponse | null> {
  try {
    const res = await fetch(`${INTERNAL_API}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as FastApiAuthResponse;
  } catch {
    return null;
  }
}

const providers = [
  Credentials({
    name: "Email and Password",
    credentials: {
      email: { label: "Email", type: "email" },
      password: { label: "Password", type: "password" },
    },
    async authorize(rawCredentials) {
      const parsed = credentialsSchema.safeParse(rawCredentials);
      if (!parsed.success) return null;

      const res = await fetch(`${INTERNAL_API}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed.data),
      });

      if (!res.ok) return null;
      const data = (await res.json()) as FastApiAuthResponse;

      return {
        id: data.user.id,
        email: data.user.email,
        name: data.user.full_name,
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
      };
    },
  }),
  ...(process.env.GOOGLE_CLIENT_ID && process.env.GOOGLE_CLIENT_SECRET
    ? [
        Google({
          clientId: process.env.GOOGLE_CLIENT_ID,
          clientSecret: process.env.GOOGLE_CLIENT_SECRET,
        }),
      ]
    : []),
];

export const { handlers, auth, signIn, signOut } = NextAuth({
  trustHost: true,
  session: { strategy: "jwt" },
  pages: {
    signIn: "/login",
  },
  providers,
  callbacks: {
    async signIn({ account, user }) {
      if (account?.provider === "google" && account.id_token) {
        try {
          const res = await fetch(`${INTERNAL_API}/api/v1/auth/google`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id_token: account.id_token }),
          });
          if (!res.ok) return false;
          const data = (await res.json()) as FastApiAuthResponse;
          user.id = data.user.id;
          user.name = data.user.full_name;
          (user as { accessToken?: string }).accessToken = data.access_token;
          (user as { refreshToken?: string }).refreshToken = data.refresh_token;
          return true;
        } catch {
          return false;
        }
      }
      return true;
    },
    async jwt({ token, user }) {
      if (user) {
        token.userId = user.id;
        token.accessToken = (user as { accessToken?: string }).accessToken;
        token.refreshToken = (user as { refreshToken?: string }).refreshToken;
        token.accessTokenExpires = token.accessToken
          ? getTokenExpiryMs(token.accessToken as string)
          : 0;
        return token;
      }

      // Refresh backend JWT automatically if expired or within 60s of expiry
      const expiresAt = (token.accessTokenExpires as number | undefined) || 0;
      const accessToken = token.accessToken as string | undefined;
      const effectiveExp = expiresAt || (accessToken ? getTokenExpiryMs(accessToken) : 0);

      if (effectiveExp && Date.now() < effectiveExp - 60_000) {
        return token;
      }

      if (token.refreshToken) {
        const refreshed = await refreshBackendToken(token.refreshToken as string);
        if (refreshed) {
          token.accessToken = refreshed.access_token;
          token.refreshToken = refreshed.refresh_token;
          token.accessTokenExpires = getTokenExpiryMs(refreshed.access_token);
          return token;
        }
      }

      // Mark token invalid so SSR pages redirect cleanly to /login
      token.accessToken = undefined;
      token.error = "RefreshAccessTokenError";
      return token;
    },
    async session({ session, token }) {
      if (session.user) {
        session.user.id = (token.userId as string) || "";
      }
      (session as { accessToken?: string }).accessToken = token.accessToken as string | undefined;
      return session;
    },
  },
});
