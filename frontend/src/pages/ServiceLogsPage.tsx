import { useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  Title,
  Stack,
  Text,
  Table,
  Badge,
  Card,
  Loader,
  Center,
  Pagination,
  Group,
} from '@mantine/core';
import dayjs from 'dayjs';
import { useServiceLogs } from '../api/hooks';
import type { DeliveryLog } from '../types';

const PAGE_SIZE = 50;

function LogRow({ log }: { log: DeliveryLog }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <Table.Tr style={{ cursor: 'pointer' }} onClick={() => setExpanded((e) => !e)}>
        <Table.Td><Text size="xs" ff="monospace">{log.action}</Text></Table.Td>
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
          <Table.Td colSpan={5} p={0}>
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

export default function ServiceLogsPage() {
  const { serviceId } = useParams<{ serviceId: string }>();
  const id = Number(serviceId);
  const [page, setPage] = useState(1);
  const { data, isLoading } = useServiceLogs(id, page);

  const logs = data?.results ?? [];
  const totalPages = data ? Math.ceil((data.count ?? logs.length) / PAGE_SIZE) : 1;

  return (
    <Stack>
      <Title order={2}>Service Logs</Title>
      {isLoading ? (
        <Center h={200}><Loader /></Center>
      ) : logs.length === 0 ? (
        <Text c="dimmed">No logs yet.</Text>
      ) : (
        <>
          <Text size="sm" c="dimmed">{data?.count ?? logs.length} records</Text>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Action</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th>Code</Table.Th>
                <Table.Th>Duration</Table.Th>
                <Table.Th>Time</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {logs.map((log) => <LogRow key={log.id} log={log} />)}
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
