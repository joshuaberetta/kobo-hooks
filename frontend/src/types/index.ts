// Shared TypeScript interfaces

export interface User {
  id: number;
  username: string;
  email: string;
}

export interface KoboConnection {
  id: number;
  label: string;
  server: 'global' | 'eu' | 'custom';
  custom_url: string;
  base_url: string;
  validated: boolean;
  validated_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface KoboConnectionPayload {
  label: string;
  server: 'global' | 'eu' | 'custom';
  custom_url?: string;
  api_key: string;
}

export interface AvailableProject {
  uid: string;
  name: string;
  deployment_status: string;
  date_modified: string;
}

export interface MonitoredProject {
  id: number;
  connection: number;
  connection_label: string;
  connection_server: string;
  base_url: string;
  kobo_uid: string;
  name: string;
  poll_interval_seconds: number;
  active: boolean;
  created_at: string;
  last_polled_at: string | null;
  last_cursor_date: string | null;
}

export interface WebhookService {
  id: number;
  project: number;
  project_name: string;
  label: string;
  action: string;
  target_url: string;
  custom_headers: string;
  active: boolean;
  created_at: string;
}

export interface DeliveryLog {
  id: number;
  service: number;
  service_label: string;
  project_id: number;
  project_name: string;
  kobo_event_id: string;
  action: string;
  payload: Record<string, unknown>;
  status: 'success' | 'failed';
  response_code: number | null;
  response_body: string;
  attempted_at: string;
  duration_ms: number | null;
}

export interface ProjectSummary {
  project_id: number;
  project_uid: string;
  project_name: string;
  last_polled_at: string | null;
  last_cursor_date: string | null;
  poller_active: boolean;
  event_counts_24h: Record<string, number>;
  delivery_health: { success: number; failed: number };
  recent_events: DeliveryLog[];
}

export interface DashboardData {
  projects: ProjectSummary[];
}

export interface PaginatedResponse<T> {
  count: number;
  limit?: number;
  offset?: number;
  next?: string | null;
  previous?: string | null;
  results: T[];
}

export interface LogFilters {
  action?: string;
  status?: string;
  service_id?: string;
  project_id?: string;
  date_from?: string;
  date_to?: string;
  limit?: number;
  offset?: number;
}

export const KOBO_ACTIONS = [
  'add-submission',
  'allow-anonymous-submissions',
  'delete-service',
  'deploy',
  'modify-submission',
  'modify-submission-validation',
  'modify-user-permissions',
  'redeploy',
  'register-service',
  'update-content',
] as const;

export type KoboAction = typeof KOBO_ACTIONS[number];

export const SYNTHETIC_ACTIONS: KoboAction[] = ['modify-submission-validation'];
