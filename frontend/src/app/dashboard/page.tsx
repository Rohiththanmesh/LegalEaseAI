import { redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { DashboardClient } from "@/components/dashboard/dashboard-client";
import type { DocumentItem } from "@/types/api";
import type { ChatSessionItem } from "@/types/chat";
import type { DeadlineItem } from "@/types/deadlines";

export default async function DashboardPage() {
  const session = await auth();
  if (!session?.accessToken) {
    redirect("/login");
  }

  let initialDocuments: DocumentItem[] = [];
  let recentChats: ChatSessionItem[] = [];
  let upcomingDeadlines: DeadlineItem[] = [];
  try {
    [initialDocuments, recentChats, upcomingDeadlines] = await Promise.all([
      apiFetch<DocumentItem[]>("/api/v1/documents", {
        token: session.accessToken,
      }),
      apiFetch<ChatSessionItem[]>("/api/v1/chat/sessions", {
        token: session.accessToken,
      }),
      apiFetch<DeadlineItem[]>("/api/v1/deadlines?upcoming_only=true", {
        token: session.accessToken,
      }),
    ]);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      redirect("/login");
    }
    initialDocuments = [];
    recentChats = [];
    upcomingDeadlines = [];
  }

  return (
    <DashboardClient
      accessToken={session.accessToken}
      initialDocuments={initialDocuments}
      recentChats={recentChats}
      upcomingDeadlines={upcomingDeadlines}
      userName={session.user?.name || ""}
    />
  );
}
