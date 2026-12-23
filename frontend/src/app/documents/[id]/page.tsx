import { notFound, redirect } from "next/navigation";
import { auth } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { DocumentWorkspace } from "@/components/workspace/document-workspace";
import type { DocumentItem } from "@/types/api";
import type { ClauseItem, DocumentPageData } from "@/types/workspace";

interface DocumentDetail extends DocumentItem {
  pages: DocumentPageData[];
}

export default async function DocumentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await auth();
  if (!session?.accessToken) {
    redirect("/login");
  }

  const { id } = await params;

  let doc: DocumentDetail;
  let allDocuments: DocumentItem[];
  let clauses: ClauseItem[];
  let signed: { url: string };

  try {
    [doc, allDocuments, clauses, signed] = await Promise.all([
      apiFetch<DocumentDetail>(`/api/v1/documents/${id}`, {
        token: session.accessToken,
      }),
      apiFetch<DocumentItem[]>(`/api/v1/documents`, {
        token: session.accessToken,
      }),
      apiFetch<ClauseItem[]>(`/api/v1/documents/${id}/clauses`, {
        token: session.accessToken,
      }),
      apiFetch<{ url: string }>(`/api/v1/documents/${id}/signed-url?variant=viewer`, {
        token: session.accessToken,
      }),
    ]);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      redirect("/login");
    }
    if (err instanceof ApiError && err.status === 404) {
      notFound();
    }
    throw err;
  }

  const publicApiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const viewerUrl = `${publicApiBase}${signed.url}`;

  return (
    <DocumentWorkspace
      accessToken={session.accessToken}
      initialDocument={doc}
      allDocuments={allDocuments}
      initialPages={doc.pages}
      initialClauses={clauses}
      viewerUrl={viewerUrl}
    />
  );
}
