export type ObligationType =
  | "deadline"
  | "notice_period"
  | "renewal"
  | "payment"
  | "recurring"
  | "expiry";

export interface DeadlineItem {
  id: string;
  document_id: string;
  document_name: string | null;
  clause_id: string | null;
  title: string;
  description: string;
  obligation_type: ObligationType;
  due_date: string | null;
  relative_expression: string | null;
  anchor_event: string | null;
  calculation_explanation: string | null;
  recurrence_rule: string | null;
  obligated_party: string | null;
  source_quote: string | null;
  source_page: number | null;
  is_completed: boolean;
  reminder_enabled: boolean;
  reminder_sent_at: string | null;
  created_at: string;
}
