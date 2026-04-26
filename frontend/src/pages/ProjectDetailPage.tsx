import { Link, useParams } from 'react-router-dom';
import {
  Title,
  Stack,
  Group,
  Badge,
  Text,
  Button,
  Card,
  Table,
  Loader,
  Center,
} from '@mantine/core';
import { IconWebhook, IconList } from '@tabler/icons-react';
import { BarChart } from '@mantine/charts';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import { useProjectSummary } from '../api/hooks';
import type { DeliveryLog } from '../types';

dayjs.extend(relativeTime);

export default function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const id = Number(projectId);
  const { data: summary, isLoading } = useProjectSummary(id);

  if (isLoading) return <Center h={200}><Loader /></Center>;
  if (!summary) return <Text c="dimmed">Project not found.</Text>;

  const chartData = Object.entries(summary.event_counts_24h).map(([action, count]) => ({
    action,
    count,
  }));

  return (
    <Stack>
      <Group justify="space-between">
        <div>
          <Title order={2}>{summary.project_name}</Title>
          <Text size="sm" c="dimmed">{summary.project_uid}</Text>
        </div>
        <Group>
          <Badge color={summary.poller_active ? 'green' : 'gray'} variant="light">
            {summary.poller_active ? 'Active' : 'Paused'}
          </Badge>
          <Button
            component={Link}
            to={`/projects/${id}/services`}
            leftSection={<IconWebhook size={16} />}
            variant="light"
          >
            Services
          </Button>
          <Button
            component={Link}
            to={`/logs?project_id=${id}`}
            leftSection={<IconList size={16} />}
            variant="light"
          >
            Logs
          </Button>
        </Group>
      </Group>

      <Group gap="xl">
        <div>
          <Text size="xs" c="dimmed">Last polled</Text>
          <Text size="sm">
            {summary.last_polled_at ? dayjs(summary.last_polled_at).fromNow() : 'Never'}
          </Text>
        </div>
        <div>
          <Text size="xs" c="dimmed">Last event</Text>
          <Text size="sm">
            {summary.last_cursor_date ? dayjs(summary.last_cursor_date).fromNow() : '—'}
          </Text>
        </div>
        <div>
          <Text size="xs" c="dimmed">Deliveries 24h</Text>
          <Text size="sm">
            <Text component="span" c="green">{summary.delivery_health.success} ok</Text>
            {' / '}
            <Text component="span" c="red">{summary.delivery_health.failed} failed</Text>
          </Text>
        </div>
      </Group>

      {chartData.length > 0 && (
        <Card withBorder radius="md" p="md">
          <Text fw={500} mb="sm">Event counts (24h)</Text>
          <BarChart
            h={180}
            data={chartData}
            dataKey="action"
            series={[{ name: 'count', color: 'blue.6' }]}
            withTooltip
          />
        </Card>
      )}

      <Card withBorder radius="md" p="md">
        <Text fw={500} mb="sm">Recent deliveries</Text>
        {summary.recent_events.length === 0 ? (
          <Text c="dimmed" size="sm">No deliveries yet.</Text>
        ) : (
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Action</Table.Th>
                <Table.Th>Service</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th>Code</Table.Th>
                <Table.Th>Time</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {summary.recent_events.map((log: DeliveryLog) => (
                <Table.Tr key={log.id}>
                  <Table.Td><Text size="xs" ff="monospace">{log.action}</Text></Table.Td>
                  <Table.Td><Text size="xs">{log.service_label}</Text></Table.Td>
                  <Table.Td>
                    <Badge
                      color={log.status === 'success' ? 'green' : 'red'}
                      variant="light"
                      size="xs"
                    >
                      {log.status}
                    </Badge>
                  </Table.Td>
                  <Table.Td><Text size="xs">{log.response_code ?? '—'}</Text></Table.Td>
                  <Table.Td>
                    <Text size="xs">{dayjs(log.attempted_at).fromNow()}</Text>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Card>
    </Stack>
  );
}
