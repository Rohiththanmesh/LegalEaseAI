import { redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { SettingsClient } from "@/components/settings/settings-client";
import type { UserProfile } from "@/types/api";

export default async function SettingsPage() {
  const session = await auth();
  if (!session?.accessToken) {
    redirect("/login");
  }

  let profile: UserProfile;
  try {
    profile = await apiFetch<UserProfile>("/api/v1/settings", {
      token: session.accessToken,
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      redirect("/login");
    }
    throw err;
  }

  return <SettingsClient accessToken={session.accessToken} initialProfile={profile} />;
}
