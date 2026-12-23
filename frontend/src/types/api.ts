export type DocumentStatus =
  | "pending"
  | "scanning"
  | "parsing"
  | "ocr"
  | "analyzing"
  | "indexing"
  | "ready"
  | "failed";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  auth_provider: string;
  is_verified: boolean;
  pii_redaction_default: boolean;
  email_notifications: boolean;
  reminder_days_before: number;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  filename: string;
  original_filename: string;
  mime_type: string;
  file_ext: string;
  file_size_bytes: number;
  status: DocumentStatus;
  status_message: string;
  error_detail: string | null;
  is_scanned: boolean;
  ocr_provider_used: string | null;
  ocr_confidence: number | null;
  low_confidence_pages: number[];
  page_count: number;
  language: string;
  pii_redaction_enabled: boolean;
  summary_json: Record<string, unknown> | null;
  extracted_fields_json: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  processed_at: string | null;
}

export interface DocumentStatusResponse {
  id: string;
  status: DocumentStatus;
  status_message: string;
  error_detail: string | null;
  is_scanned: boolean;
  ocr_provider_used: string | null;
  ocr_confidence: number | null;
  low_confidence_pages: number[];
  page_count: number;
  processed_at: string | null;
}

export interface UploadResultItem {
  document: DocumentItem | null;
  filename: string;
  success: boolean;
  error: string | null;
}

export interface MultiUploadResponse {
  results: UploadResultItem[];
}
