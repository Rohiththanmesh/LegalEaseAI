import type { BoundingBox } from "@/types/workspace";

export interface CitationItem {
  index: number;
  chunk_id: string;
  document_id: string;
  document_name: string;
  clause_id: string | null;
  clause_number: string | null;
  clause_heading: string | null;
  page_start: number;
  page_end: number;
  quote: string;
  bboxes: BoundingBox[];
  claim_text: string;
  verified: boolean;
}

export interface DroppedClaim {
  text: string;
  quote?: string;
  issues: string[];
}

export interface ChatMessageItem {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  confidence: number | null;
  not_found: boolean;
  citations_json: CitationItem[];
  flags_json: string[];
  structured_response_json: {
    disclaimer?: string;
    raw_llm_confidence?: number;
    calibrated_confidence?: number;
    dropped_claims?: DroppedClaim[];
    provider?: string;
  } | null;
  created_at: string;
}

export interface ChatSessionItem {
  id: string;
  title: string;
  document_ids_json: string[];
  created_at: string;
  updated_at: string;
}

export interface ChatSessionDetail extends ChatSessionItem {
  messages: ChatMessageItem[];
}

export interface ChatAskResponse {
  session_id: string;
  user_message: ChatMessageItem;
  assistant_message: ChatMessageItem;
  verification: {
    verified_claim_count: number;
    dropped_claim_count: number;
    raw_llm_confidence: number;
    calibrated_confidence: number;
    dropped_claims: DroppedClaim[];
    flags: string[];
    disclaimer: string;
  };
}
