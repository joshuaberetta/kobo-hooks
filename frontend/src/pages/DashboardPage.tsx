import { Link } from 'react-router-dom';
import {
  Title,
  Grid,
  Card,
  Text,
  Badge,
  Group,
  Stack,
  Alert,
  Button,
  Loader,
  Center,
  Progress,
} from '@mantine/core';
import { IconAlertCircle, IconPlugConnected } from '@tabler/icons-react';
import { BarChart } from '@mantine/charts';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import { useDashboard } from '../api/hooks';
import type { ProjectSummary } from '../types';

dayjs.extend(relativeTime);

function ProjectCard({ summary }: { summary: ProjectSummary }) {
  const total = summary.delivery_health.success + summary.delivery_health.failed;
  const successRate = total > 0 ? (summary.delivery_health.success / total) * 100 : 100;

  const chartData = Object.entries(summary.event_counts_24h).map(([action, count]) => ({
    action: action.replace('modify-submission-validation', 'msv'),
    count,
  }));

  return (
    <Card withBorder radius="md" p="md">
      <Group justify="space-between" mb="xs">
        <Text fw={600} truncate style={{ maxWidth: 200 }}>
          {summary.project_name}
        </Text>
        <Badge color={summary.poller_active ? 'green' : 'gray'} variant="light" size="sm">
          {summary.poller_active ? 'Active' : 'Paused'}
        </Badge>
      </Group>

      <Text size="xs" c="dimmed" mb="xs">
        Last polled:{' '}
        {summary.last_polled_at
          ? dayjs(summary.last_polled_at).fromNow()
          : 'Never'}
      </Text>

      {chartData.length > 0 && (
        <BarChart
          h={80}
          data={chartData}
          dataKey="action"
          series={[{ name: 'count', color: 'blue.6' }]}
          withTooltip
          withXAxis={false}
          withYAxis={false}
          mb="xs"
        />
      )}

      <Text size="xs" mb={4}>
        Delivery health (24h)
      </Text>
      <Progress.Root size="sm" mb="xs">
        <Progress.Section value={successRate} color="green" />
        <Progress.Section value={100 - successRate} color="red" />
      </Progress.Root>
      <Group gap="xs">
        <Text size="xs" c="green">{summary.delivery_health.success} ok</Text>
        <Text size="xs" c="red">{summary.delivery_health.failed} failed</Text>
      </Group>

      <Button
        component={Link}
        to={`/projects/${summary.project_id}`}
        variant="light"
        size="xs"
        mt="sm"
        fullWidth
      >
        View detail
      </Button>
    </Card>
  );
}

export default function DashboardPage() {
  const { data, isLoading } = useDashboard();

  if (isLoading) {
    return (
      <Center h={200}>
        <Loader />
      </Center>
    );
  }

  const hasNoConnections = !data || data.projects.length === 0;

  return (
    <Stack>
      <Title order={2}>Dashboard</Title>

      {hasNoConnections && (
        <Alert icon={<IconAlertCircle size={16} />} color="blue" variant="light">
          No monitored projects yet.{' '}
          <Button
            component={Link}
            to="/connections/new"
            variant="transparent"
            size="compact-sm"
            p={0}
            leftSection={<IconPlugConnected size={14} />}
          >
            Add a connection
          </Button>{' '}
          to get started.
        </Alert>
      )}

      <Grid>
        {data?.projects.map((summary) => (
          <Grid.Col key={summary.project_id} span={{ base: 12, sm: 6, lg: 4 }}>
            <ProjectCard summary={summary} />
          </Grid.Col>
        ))}
      </Grid>
    </Stack>
  );
}
