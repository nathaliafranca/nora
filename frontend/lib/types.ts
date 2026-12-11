// Types mirroring the backend contracts (backend/app/schemas.py).

export type Role = "admin" | "employee";
export type AnswerStatus = "answered" | "abstained" | "error";
export type IndexingStatus = "pending" | "processing" | "indexed" | "error";
export type PublicationStatus = "draft" | "published" | "archived";
export type Rating = "up" | "down";

export interface Department { id: string; name: string }

export interface User {
  id: string;
  name: string;
  email: string;
  role: Role;
  job_title: string | null;
  department: Department | null;
}

export interface Category { id: string; name: string; slug: string }

export interface Version {
  id: string;
  version_number: number;
  original_filename: string;
  mime_type: string;
  indexing_status: IndexingStatus;
  error_message: string | null;
  chunk_count: number;
  created_at: string;
  indexed_at: string | null;
  is_active: boolean;
}

export interface DocumentSummary {
  id: string;
  title: string;
  description: string | null;
  kind: "file" | "article";
  category: Category;
  owner_name: string;
  publication_status: PublicationStatus;
  active_version: Version | null;
  latest_version: Version | null;
  departments: Department[];
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentDetail extends DocumentSummary { versions: Version[] }

export interface DocumentContent {
  document_id: string;
  title: string;
  version_number: number;
  text: string;
}

export interface Citation {
  label: number;
  document_id: string;
  document_title: string;
  version_number: number;
  page: number | null;
  section: string | null;
  excerpt: string;
}

export interface ChatResponse {
  conversation_id: string;
  message_id: string;
  status: AnswerStatus;
  answer: string;
  citations: Citation[];
  hr_contact: string | null;
}

export interface Conversation { id: string; title: string; created_at: string; updated_at: string }

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: AnswerStatus | null;
  citations: Citation[];
  rating: Rating | null;
  hr_contact: string | null;
  created_at: string;
}

export interface ConversationDetail extends Conversation { messages: Message[] }

export interface AssistantConfig {
  company_name: string;
  welcome_message: string;
  suggested_questions: string[];
  hr_contact: string;
}

export interface Metrics {
  total_employees: number;
  active_users_30d: number;
  total_questions: number;
  answered: number;
  abstained: number;
  errors: number;
  satisfaction_rate: number | null;
  feedback_count: number;
  documents_published: number;
  documents_with_errors: number;
  avg_latency_ms: number | null;
  p95_latency_ms: number | null;
  top_categories: { name: string; count: number }[];
  top_documents: { name: string; count: number }[];
  questions_per_day: { day: string; count: number }[];
}

export type ReviewClassification =
  | "missing_info"
  | "outdated_info"
  | "wrong_answer"
  | "retrieval_problem"
  | "incomplete_answer"
  | "interpretation_problem"
  | "technical_failure";

export interface ReviewEntry {
  message_id: string;
  question: string;
  answer: string;
  status: AnswerStatus;
  rating: Rating | null;
  feedback_comment: string | null;
  citations: Citation[];
  created_at: string;
  classification: ReviewClassification | null;
  curator_notes: string | null;
  review_status: "open" | "resolved";
}

export interface Execution {
  id: string;
  request_id: string;
  created_at: string;
  llm_provider: string;
  llm_model: string;
  embedding_model: string;
  status: AnswerStatus;
  retrieval_ms: number;
  generation_ms: number;
  total_ms: number;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
  retrieved: { chunk_id: string; document_id: string; score: number }[];
  suspected_injection: boolean;
  error: string | null;
}
