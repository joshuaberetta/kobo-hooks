import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient } from './client';
import type {
  User,
  KoboConnection,
  KoboConnectionPayload,
  AvailableProject,
  MonitoredProject,
  WebhookService,
  DeliveryLog,
  ProjectSummary,
  DashboardData,
  PaginatedResponse,
  LogFilters,
} from '../types';

// ── Auth ──────────────────────────────────────────────────────────────────────

export function useCurrentUser() {
  return useQuery<User>({
    queryKey: ['currentUser'],
    queryFn: () => apiClient.get('/api/auth/me/').then((r) => r.data),
  });
}

// ── Connections ───────────────────────────────────────────────────────────────

export function useConnections() {
  return useQuery<PaginatedResponse<KoboConnection>>({
    queryKey: ['connections'],
    queryFn: () => apiClient.get('/api/connections/').then((r) => r.data),
  });
}

export function useConnection(id: number) {
  return useQuery<KoboConnection>({
    queryKey: ['connections', id],
    queryFn: () => apiClient.get(`/api/connections/${id}/`).then((r) => r.data),
    enabled: !!id,
  });
}

export function useCreateConnection() {
  const qc = useQueryClient();
  return useMutation<KoboConnection, Error, KoboConnectionPayload>({
    mutationFn: (data) => apiClient.post('/api/connections/', data).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['connections'] }),
  });
}

export function useUpdateConnection(id: number) {
  const qc = useQueryClient();
  return useMutation<KoboConnection, Error, Partial<KoboConnectionPayload>>({
    mutationFn: (data) => apiClient.patch(`/api/connections/${id}/`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['connections'] });
      qc.invalidateQueries({ queryKey: ['connections', id] });
    },
  });
}

export function useDeleteConnection() {
  const qc = useQueryClient();
  return useMutation<void, Error, number>({
    mutationFn: (id) => apiClient.delete(`/api/connections/${id}/`).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['connections'] }),
  });
}

export function useValidateConnection() {
  const qc = useQueryClient();
  return useMutation<{ detail: string }, Error, number>({
    mutationFn: (id) =>
      apiClient.post(`/api/connections/${id}/validate/`).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['connections'] }),
  });
}

// ── Projects ──────────────────────────────────────────────────────────────────

export function useAvailableProjects(connectionId: number) {
  return useQuery<{ count: number; results: AvailableProject[] }>({
    queryKey: ['available-projects', connectionId],
    queryFn: () =>
      apiClient
        .get(`/api/connections/${connectionId}/available-projects/`)
        .then((r) => r.data),
    enabled: !!connectionId,
  });
}

export function useMonitoredProjects(connectionId: number) {
  return useQuery<PaginatedResponse<MonitoredProject>>({
    queryKey: ['projects', connectionId],
    queryFn: () =>
      apiClient
        .get(`/api/connections/${connectionId}/projects/`)
        .then((r) => r.data),
    enabled: !!connectionId,
  });
}

export function useAllProjects() {
  return useQuery<PaginatedResponse<MonitoredProject>>({
    queryKey: ['projects'],
    queryFn: () => apiClient.get('/api/projects/?limit=200').then((r) => r.data),
  });
}

export function useAllServices() {
  return useQuery<PaginatedResponse<WebhookService>>({
    queryKey: ['services'],
    queryFn: () => apiClient.get('/api/services/?limit=200').then((r) => r.data),
  });
}

export function useAddProject(connectionId: number) {
  const qc = useQueryClient();
  return useMutation<
    MonitoredProject,
    Error,
    { kobo_uid: string; name: string; poll_interval_seconds?: number }
  >({
    mutationFn: (data) =>
      apiClient
        .post(`/api/connections/${connectionId}/projects/`, data)
        .then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['projects', connectionId] }),
  });
}

export function useUpdateProject() {
  const qc = useQueryClient();
  return useMutation<
    MonitoredProject,
    Error,
    { id: number; data: Partial<MonitoredProject> }
  >({
    mutationFn: ({ id, data }) =>
      apiClient.patch(`/api/projects/${id}/`, data).then((r) => r.data),
    onSuccess: (project) => {
      qc.invalidateQueries({ queryKey: ['projects'] });
      qc.invalidateQueries({ queryKey: ['project', project.id] });
    },
  });
}

export function useDeleteProject() {
  const qc = useQueryClient();
  return useMutation<void, Error, number>({
    mutationFn: (id) => apiClient.delete(`/api/projects/${id}/`).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['projects'] }),
  });
}

export function useProjectSummary(id: number) {
  return useQuery<ProjectSummary>({
    queryKey: ['project-summary', id],
    queryFn: () => apiClient.get(`/api/projects/${id}/summary/`).then((r) => r.data),
    enabled: !!id,
  });
}

// ── Services ──────────────────────────────────────────────────────────────────

export function useServices(projectId: number) {
  return useQuery<PaginatedResponse<WebhookService>>({
    queryKey: ['services', projectId],
    queryFn: () =>
      apiClient.get(`/api/projects/${projectId}/services/`).then((r) => r.data),
    enabled: !!projectId,
  });
}

export function useCreateService(projectId: number) {
  const qc = useQueryClient();
  return useMutation<
    WebhookService,
    Error,
    { label: string; action: string; target_url: string; custom_headers?: string; active?: boolean }
  >({
    mutationFn: (data) =>
      apiClient.post(`/api/projects/${projectId}/services/`, data).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['services', projectId] }),
  });
}

export function useUpdateService() {
  const qc = useQueryClient();
  return useMutation<WebhookService, Error, { id: number; data: Partial<WebhookService> }>({
    mutationFn: ({ id, data }) =>
      apiClient.patch(`/api/services/${id}/`, data).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['services'] }),
  });
}

export function useDeleteService() {
  const qc = useQueryClient();
  return useMutation<void, Error, number>({
    mutationFn: (id) => apiClient.delete(`/api/services/${id}/`).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['services'] }),
  });
}

// ── Logs ──────────────────────────────────────────────────────────────────────

export function useLogs(filters: LogFilters = {}) {
  return useQuery<{ count: number; limit: number; offset: number; results: DeliveryLog[] }>({
    queryKey: ['logs', filters],
    queryFn: () =>
      apiClient
        .get('/api/logs/', { params: filters })
        .then((r) => r.data),
  });
}

export function useServiceLogs(serviceId: number, page = 1, pageSize = 50) {
  return useQuery<PaginatedResponse<DeliveryLog>>({
    queryKey: ['service-logs', serviceId, page],
    queryFn: () =>
      apiClient
        .get(`/api/services/${serviceId}/logs/`, {
          params: { limit: pageSize, offset: (page - 1) * pageSize },
        })
        .then((r) => r.data),
    enabled: !!serviceId,
  });
}

// ── Dashboard ─────────────────────────────────────────────────────────────────

export function useDashboard() {
  return useQuery<DashboardData>({
    queryKey: ['dashboard'],
    queryFn: () => apiClient.get('/api/dashboard/').then((r) => r.data),
    refetchInterval: 30000,
  });
}
