import { Link } from 'react-router-dom';
import {
  Title,
  Button,
  Table,
  Badge,
  Group,
  ActionIcon,
  Stack,
  Text,
  Loader,
  Center,
  Tooltip,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { modals } from '@mantine/modals';
import {
  IconPlus,
  IconPencil,
  IconTrash,
  IconRefresh,
  IconFolderOpen,
} from '@tabler/icons-react';
import dayjs from 'dayjs';
import { useConnections, useDeleteConnection, useValidateConnection } from '../api/hooks';

export default function ConnectionsPage() {
  const { data, isLoading } = useConnections();
  const deleteConn = useDeleteConnection();
  const validateConn = useValidateConnection();

  function confirmDelete(id: number, label: string) {
    modals.openConfirmModal({
      title: 'Delete connection',
      children: <Text size="sm">Delete "{label}"? All monitored projects and services will also be removed.</Text>,
      labels: { confirm: 'Delete', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => deleteConn.mutate(id),
    });
  }

  async function handleValidate(id: number) {
    try {
      await validateConn.mutateAsync(id);
      notifications.show({ color: 'green', message: 'Connection validated successfully.' });
    } catch {
      notifications.show({ color: 'red', message: 'Validation failed.' });
    }
  }

  if (isLoading) return <Center h={200}><Loader /></Center>;

  const rows = data?.results ?? [];

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Connections</Title>
        <Button component={Link} to="/connections/new" leftSection={<IconPlus size={16} />}>
          Add connection
        </Button>
      </Group>

      {rows.length === 0 ? (
        <Text c="dimmed">No connections yet.</Text>
      ) : (
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Label</Table.Th>
              <Table.Th>Server</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th>Validated at</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((conn) => (
              <Table.Tr key={conn.id}>
                <Table.Td>{conn.label}</Table.Td>
                <Table.Td>{conn.base_url}</Table.Td>
                <Table.Td>
                  <Badge color={conn.validated ? 'green' : 'gray'} variant="light">
                    {conn.validated ? 'Validated' : 'Unvalidated'}
                  </Badge>
                </Table.Td>
                <Table.Td>
                  {conn.validated_at ? dayjs(conn.validated_at).format('MMM D, YYYY HH:mm') : '—'}
                </Table.Td>
                <Table.Td>
                  <Group gap="xs" justify="flex-end">
                    <Tooltip label="Projects">
                      <ActionIcon
                        component={Link}
                        to={`/connections/${conn.id}/projects`}
                        variant="subtle"
                      >
                        <IconFolderOpen size={16} />
                      </ActionIcon>
                    </Tooltip>
                    <Tooltip label="Revalidate">
                      <ActionIcon
                        variant="subtle"
                        onClick={() => handleValidate(conn.id)}
                        loading={validateConn.isPending}
                      >
                        <IconRefresh size={16} />
                      </ActionIcon>
                    </Tooltip>
                    <Tooltip label="Edit">
                      <ActionIcon
                        component={Link}
                        to={`/connections/${conn.id}`}
                        variant="subtle"
                      >
                        <IconPencil size={16} />
                      </ActionIcon>
                    </Tooltip>
                    <Tooltip label="Delete">
                      <ActionIcon
                        variant="subtle"
                        color="red"
                        onClick={() => confirmDelete(conn.id, conn.label)}
                      >
                        <IconTrash size={16} />
                      </ActionIcon>
                    </Tooltip>
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </Stack>
  );
}
