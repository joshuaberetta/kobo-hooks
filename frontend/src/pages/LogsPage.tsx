import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Title,
  Stack,
  Group,
  Select,
  Badge,
  Text,
  ActionIcon,
  Tooltip,
  Table,
  Card,
  Loader,
  Center,
  Pagination,
} from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import { IconRefresh } from '@tabler/icons-react';
import dayjs from 'dayjs';
import { useLogs, useAllProjects, useAllServices } from '../api/hooks';
import { useQueryClient } from '@tanstack/react-query';
import { KOBO_ACTIONS } from '../types';
import type { DeliveryLog } from '../types';

const PAGE_SIZE = 50;

function LogRow({ log }: { log: DeliveryLog }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <Table.Tr
        style={{ cursor: 'pointer' }}
        onClick={() => setExpanded((e) => !e)}
      >
        <Table.Td><Text size="xs" ff="monospace">{log.action}</Text></Table.Td>
        <Table.Td><Text size="xs">{log.project_name}</Text></Table.Td>
        <Table.Td><Text size="xs">{log.service_label}</Text></Table.Td>
        <Table.Td>
          <Badge color={log.status === 'success' ? 'green' : 'red'} variant="light" size="xs">
            {log.status}
          </Badge>
        </Table.Td>
        <Table.Td><Text size="xs">{log.response_code ?? '—'}</Text></Table.Td>
        <Table.Td><Text size="xs">{log.duration_ms != null ? `${log.duration_ms}ms` : '—'}</Text></Table.Td>
        <Table.Td><Text size="xs">{dayjs(log.attempted_at).format('MMM D HH:mm:ss')}</Text></Table.Td>
      </Table.Tr>
      {expanded && (
        <Table.Tr>
          <Table.Td colSpan={7} p={0}>
            <Card bg="gray.0" radius={0} p="md">
              <Text size="xs" fw={600} mb="xs">Payload</Text>
              <Text size="xs" ff="monospace" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
                {JSON.stringify(log.payload, null, 2)}
              </Text>
              {log.response_body && (
                <>
                  <Text size="xs" fw={600} mt="sm" mb="xs">Response Body</Text>
                  <Text size="xs" ff="monospace" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
                    {log.response_body}
                  </Text>
                </>
              )}
            </Card>
          </Table.Td>
        </Table.Tr>
      )}
    </>
  );
}

export default function LogsPage() {
  const [searchParams] = useSearchParams();
  const [actionFilter, setActionFilter] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<string | null>(null);
  const [projectFilter, setProjectFilter] = useState<string | null>(
    searchParams.get('project_id')
  );
  const [serviceFilter, setServiceFilter] = useState<string | null>(null);
  const [dateFrom, setDateFrom] = useState<string | null>(null);
  const [dateTo, setDateTo] = useState<string | null>(null);
  const [page, setPage] = useState(1);

  const { data: allProjects } = useAllProjects();
  const { data: allServices } = useAllServices();

  const filters = {
    ...(actionFilter && { action: actionFilter }),
    ...(statusFilter && { status: statusFilter }),
    ...(projectFilter && { project_id: projectFilter }),
    ...(serviceFilter && { service_id: serviceFilter }),
    ...(dateFrom && { date_from: dayjs(dateFrom).toISOString() }),
    ...(dateTo && { date_to: dayjs(dateTo).endOf('day').toISOString() }),
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  };

  const { data, isLoading } = useLogs(filters);
  const qc = useQueryClient();

  const totalPages = data ? Math.ceil(data.count / PAGE_SIZE) : 1;

  const projectOptions = (allProjects?.results ?? []).map((p) => ({
    value: String(p.id),
    label: p.name,
  }));

  const serviceOptions = (allServices?.results ?? []).map((s) => ({
    value: String(s.id),
    label: `${s.label} (${s.action})`,
  }));

  function resetPage() {
    setPage(1);
  }

  return (
    <Stack>
      <Group justify="space-between" align="center">
        <Title order={2}>Delivery Logs</Title>
        <Tooltip label="Refresh" withArrow>
          <ActionIcon
            variant="subtle"
            size="lg"
            onClick={() => qc.invalidateQueries({ queryKey: ['logs'] })}
          >
            <IconRefresh size={16} />
          </ActionIcon>
        </Tooltip>
      </Group>

      <Group wrap="wrap" gap="sm">
        <Select
          placeholder="All projects"
          data={projectOptions}
          value={projectFilter}
          onChange={(v) => { setProjectFilter(v); resetPage(); }}
          clearable
          w={200}
        />
        <Select
          placeholder="All services"
          data={serviceOptions}
          value={serviceFilter}
          onChange={(v) => { setServiceFilter(v); resetPage(); }}
          clearable
          w={220}
        />
        <Select
          placeholder="All actions"
          data={KOBO_ACTIONS.map((a) => ({ value: a, label: a }))}
          value={actionFilter}
          onChange={(v) => { setActionFilter(v); resetPage(); }}
          clearable
          w={220}
        />
        <Select
          placeholder="All statuses"
          data={[
            { value: 'success', label: 'Success' },
            { value: 'failed', label: 'Failed' },
          ]}
          value={statusFilter}
          onChange={(v) => { setStatusFilter(v); resetPage(); }}
          clearable
          w={160}
        />
        <DatePickerInput
          placeholder="From date"
          value={dateFrom}
          onChange={(v) => { setDateFrom(v); resetPage(); }}
          clearable
          w={160}
        />
        <DatePickerInput
          placeholder="To date"
          value={dateTo}
          onChange={(v) => { setDateTo(v); resetPage(); }}
          clearable
          w={160}
        />
      </Group>

      {isLoading ? (
        <Center h={200}><Loader /></Center>
      ) : (data?.results ?? []).length === 0 ? (
        <Text c="dimmed">No logs found.</Text>
      ) : (
        <>
          <Text size="sm" c="dimmed">{data?.count ?? 0} records</Text>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Action</Table.Th>
                <Table.Th>Project</Table.Th>
                <Table.Th>Service</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th>Code</Table.Th>
                <Table.Th>Duration</Table.Th>
                <Table.Th>Time</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {(data?.results ?? []).map((log) => (
                <LogRow key={log.id} log={log} />
              ))}
            </Table.Tbody>
          </Table>
          {totalPages > 1 && (
            <Group justify="center">
              <Pagination total={totalPages} value={page} onChange={setPage} />
            </Group>
          )}
        </>
      )}
    </Stack>
  );
}
