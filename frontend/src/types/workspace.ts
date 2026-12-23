export type RiskLevel = "low" | "medium" | "high";

export const CLAUSE_TAGS = [
  "Parties",
  "Term",
  "Payment",
  "Termination",
  "Renewal",
  "Liability",
  "Indemnity",
  "Confidentiality",
  "IP",
  "Dispute Resolution",
  "Governing Law",
  "Non-compete",
  "Force Majeure",
  "Other",
] as const;

export type ClauseTag = (typeof CLAUSE_TAGS)[number];

export interface BoundingBox {
  page: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  label?: string;
}

export interface CrossReference {
  raw_text: string;
  target_label: string;
  target_clause_id: string | null;
  target_clause_number: string | null;
  target_heading: string | null;
  target_page: number | null;
}

export interface ClauseItem {
  id: string;
  document_id: string;
  parent_clause_id: string | null;
  clause_number: string | null;
  heading: string | null;
  order_index: number;
  tag: ClauseTag;
  original_text: string;
  page_start: number;
  page_end: number;
  bboxes_json: BoundingBox[];
  simple_explanation: string | null;
  what_this_means: string | null;
  obligated_party: string | null;
  risk_level: RiskLevel | null;
  risk_reason: string | null;
  is_ambiguous: boolean;
  is_jurisdiction_dependent: boolean;
  ambiguity_note: string | null;
  cross_refs_json: CrossReference[];
  created_at: string;
}

export interface DocumentSummaryData {
  executive_summary?: string;
  overall_risk_level?: RiskLevel;
  key_risks?: string[];
}

export interface ExtractedFieldsData {
  document_type?: string;
  parties?: string[];
  effective_date?: string | null;
  end_date?: string | null;
  amounts?: string[];
  notice_periods?: string[];
  penalties?: string[];
  governing_law?: string | null;
}

export interface DocumentPageData {
  page_number: number;
  width: number;
  height: number;
  text: string;
  is_ocr: boolean;
  ocr_confidence: number | null;
  is_low_confidence: boolean;
}
