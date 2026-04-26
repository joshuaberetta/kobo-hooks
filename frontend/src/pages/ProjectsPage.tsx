import { useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  Title,
  Grid,
  Card,
  Text,
  Badge,
  Button,
  ActionIcon,
  Tooltip,
  TextInput,
  Switch,
  NumberInput,
  Stack,
  Group,
  Loader,
  Center,
  ScrollArea,
} from '@mantine/core';
import { modals } from '@mantine/modals';
import { notifications } from '@mantine/notifications';
import { IconPlus, IconSearch, IconTrash } from '@tabler/icons-react';
import {
  useAvailableProjects,
  useMonitoredProjects,
  useAddProject,
  useUpdateProject,
  useDeleteProject,
} from '../api/hooks';
import type { MonitoredProject } from '../types';

export default function ProjectsPage() {
  const { connectionId } = useParams<{ connectionId: string }>();
  const id = Number(connectionId);
  const [search, setSearch] = useState('');

  const { data: available, isLoading: loadingAvailable } = useAvailableProjects(id);
  const { data: monitored, isLoading: loadingMonitored } = useMonitoredProjects(id);
  const addProject = useAddProject(id);
  const updateProject = useUpdateProject();
  const deleteProject = useDeleteProject();

  const monitoredUids = new Set((monitored?.results ?? []).map((p) => p.kobo_uid));

  async function handleAdd(uid: string, name: string) {
    try {
      await addProject.mutateAsync({ kobo_uid: uid, name });
      notifications.show({ color: 'green', message: `"${name}" added to monitoring.` });
    } catch {
      notifications.show({ color: 'red', message: 'Failed to add project.' });
    }
  }

  async function handleToggleActive(project: MonitoredProject) {
    try {
      await updateProject.mutateAsync({ id: project.id, data: { active: !project.active } });
    } catch {
      notifications.show({ color: 'red', message: 'Failed to update project.' });
    }
  }

  function handleDelete(project: MonitoredProject) {
    modals.openConfirmModal({
      title: 'Remove project',
      children: (
        <Text size="sm">
          Remove "{project.name}" from monitoring? All associated services and delivery logs will
          also be permanently deleted.
        </Text>
      ),
      labels: { confirm: 'Remove', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () =>
        deleteProject.mutate(project.id, {
          onError: () =>
            notifications.show({ color: 'red', message: 'Failed to remove project.' }),
        }),
    });
  }

  async function handleIntervalChange(project: MonitoredProject, seconds: number) {
    try {
      await updateProject.mutateAsync({
        id: project.id,
        data: { poll_interval_seconds: seconds },
      });
    } catch {
      notifications.show({ color: 'red', message: 'Failed to update interval.' });
    }
  }

  const filteredAvailable = (available?.results ?? []).filter((p) =>
    p.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <Stack>
      <Title order={2}>Projects</Title>
      <Grid>
        {/* Available projects */}
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Text fw={600} mb="sm">Available on Kobo</Text>
            <TextInput
              placeholder="Search..."
              leftSection={<IconSearch size={14} />}
              value={search}
              onChange={(e) => setSearch(e.currentTarget.value)}
              mb="sm"
            />
            {loadingAvailable ? (
              <Center h={100}><Loader size="sm" /></Center>
            ) : (
              <ScrollArea h={400}>
                <Stack gap={0}>
                    {filteredAvailable.map((p, i) => (
                      <Group
                        key={p.uid}
                        justify="space-between"
                        wrap="nowrap"
                        align="center"
                        py="xs"
                        style={{ borderTop: i > 0 ? '1px solid var(--mantine-color-default-border)' : undefined }}
                      >
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <Text size="sm">{p.name}</Text>
                          <Text size="xs" c="dimmed">{p.uid}</Text>
                        </div>
                        <Group gap="xs" wrap="nowrap" style={{ flexShrink: 0 }}>
                          <Badge variant="light" size="xs">
                            {p.deployment_status}
                          </Badge>
                          <Button
                            size="xs"
                            variant="light"
                            leftSection={<IconPlus size={12} />}
                            disabled={monitoredUids.has(p.uid)}
                            onClick={() => handleAdd(p.uid, p.name)}
                            loading={addProject.isPending}
                          >
                            {monitoredUids.has(p.uid) ? 'Added' : 'Monitor'}
                          </Button>
                        </Group>
                      </Group>
                    ))}
                </Stack>
              </ScrollArea>
            )}
          </Card>
        </Grid.Col>

        {/* Monitored projects */}
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder radius="md" p="md" h="100%">
            <Text fw={600} mb="sm">Monitored Projects</Text>
            {loadingMonitored ? (
              <Center h={100}><Loader size="sm" /></Center>
            ) : (monitored?.results ?? []).length === 0 ? (
              <Text c="dimmed" size="sm">None yet.</Text>
            ) : (
              <ScrollArea h={400}>
                <Stack gap="sm">
                  {(monitored?.results ?? []).map((project) => (
                    <Card key={project.id} withBorder radius="sm" p="sm">
                      <Group justify="space-between" mb="xs">
                        <div>
                          <Text size="sm" fw={500}>{project.name}</Text>
                          <Text size="xs" c="dimmed">{project.kobo_uid}</Text>
                        </div>
                        <Group gap="xs" wrap="nowrap">
                          <Switch
                            checked={project.active}
                            onChange={() => handleToggleActive(project)}
                            size="sm"
                          />
                          <Tooltip label="Remove from monitoring" withArrow>
                            <ActionIcon
                              variant="subtle"
                              color="red"
                              size="sm"
                              onClick={() => handleDelete(project)}
                            >
                              <IconTrash size={14} />
                            </ActionIcon>
                          </Tooltip>
                        </Group>
                      </Group>
                      <Group gap="xs">
                        <Text size="xs">Poll every</Text>
                        <NumberInput
                          size="xs"
                          min={10}
                          step={10}
                          w={80}
                          value={project.poll_interval_seconds}
                          onBlur={(e) =>
                            handleIntervalChange(project, Number(e.currentTarget.value))
                          }
                        />
                        <Text size="xs">seconds</Text>
                      </Group>
                    </Card>
                  ))}
                </Stack>
              </ScrollArea>
            )}
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
