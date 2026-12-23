import { redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { DeadlinesTrackerClient } from "@/components/deadlines/deadlines-tracker-client";
import type { DeadlineItem } from "@/types/deadlines";

export default async function DeadlinesPage() {
  const session = await auth();
  if (!session?.accessToken) {
    redirect("/login");
  }

  let initialDeadlines: DeadlineItem[] = [];
  try {
    initialDeadlines = await apiFetch<DeadlineItem[]>("/api/v1/deadlines", {
      token: session.accessToken,
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      redirect("/login");
    }
    initialDeadlines = [];
  }

  return (
    <DeadlinesTrackerClient
      accessToken={session.accessToken}
      initialDeadlines={initialDeadlines}
    />
  );
}
