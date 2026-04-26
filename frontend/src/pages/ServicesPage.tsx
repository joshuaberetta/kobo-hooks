import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  Title,
  Stack,
  Group,
  Button,
  Badge,
  Text,
  Card,
  ActionIcon,
  Switch,
  Modal,
  TextInput,
  Select,
  Loader,
  Center,
  Accordion,
  Tooltip,
} from '@mantine/core';
import { useForm } from '@mantine/form';
import { useDisclosure } from '@mantine/hooks';
import { notifications } from '@mantine/notifications';
import { modals } from '@mantine/modals';
import { IconPlus, IconTrash, IconPencil, IconList } from '@tabler/icons-react';
import { useServices, useCreateService, useUpdateService, useDeleteService } from '../api/hooks';
import { KOBO_ACTIONS, SYNTHETIC_ACTIONS } from '../types';
import type { WebhookService } from '../types';

const ACTION_OPTIONS = KOBO_ACTIONS.map((a) => ({
  value: a,
  label: SYNTHETIC_ACTIONS.includes(a as never) ? `${a} (synthetic)` : a,
}));

// Dynamic key-value header builder
function HeadersBuilder({
  value,
  onChange,
}: {
  value: Record<string, string>;
  onChange: (v: Record<string, string>) => void;
}) {
  const entries = Object.entries(value);

  function addRow() {
    onChange({ ...value, '': '' });
  }

  function updateKey(oldKey: string, newKey: string) {
    const next: Record<string, string> = {};
    for (const [k, v] of Object.entries(value)) {
      next[k === oldKey ? newKey : k] = v;
    }
    onChange(next);
  }

  function updateValue(key: string, val: string) {
    onChange({ ...value, [key]: val });
  }

  function removeRow(key: string) {
    const next = { ...value };
    delete next[key];
    onChange(next);
  }

  return (
    <Stack gap="xs">
      {entries.map(([k, v], i) => (
        <Group key={i} gap="xs">
          <TextInput
            placeholder="Header name"
            value={k}
            onChange={(e) => updateKey(k, e.currentTarget.value)}
            style={{ flex: 1 }}
          />
          <TextInput
            placeholder="Value"
            value={v}
            onChange={(e) => updateValue(k, e.currentTarget.value)}
            style={{ flex: 1 }}
          />
          <ActionIcon variant="subtle" color="red" onClick={() => removeRow(k)}>
            <IconTrash size={14} />
          </ActionIcon>
        </Group>
      ))}
      <Button variant="subtle" size="xs" leftSection={<IconPlus size={12} />} onClick={addRow}>
        Add header
      </Button>
    </Stack>
  );
}

function ServiceModal({
  opened,
  onClose,
  projectId,
  service,
}: {
  opened: boolean;
  onClose: () => void;
  projectId: number;
  service?: WebhookService;
}) {
  const createService = useCreateService(projectId);
  const updateService = useUpdateService();

  const [headers, setHeaders] = useState<Record<string, string>>(
    service ? JSON.parse(service.custom_headers || '{}') : {}
  );

  const form = useForm({
    initialValues: {
      label: service?.label ?? '',
      action: service?.action ?? '',
      target_url: service?.target_url ?? '',
    },
    validate: {
      label: (v) => (!v ? 'Required' : null),
      action: (v) => (!v ? 'Required' : null),
      target_url: (v) => (!v ? 'Required' : null),
    },
  });

  async function handleSubmit(values: typeof form.values) {
    const payload = {
      ...values,
      custom_headers: JSON.stringify(headers),
    };
    try {
      if (service) {
        await updateService.mutateAsync({ id: service.id, data: payload });
        notifications.show({ color: 'green', message: 'Service updated.' });
      } else {
        await createService.mutateAsync(payload);
        notifications.show({ color: 'green', message: 'Service created.' });
      }
      onClose();
    } catch {
      notifications.show({ color: 'red', message: 'Failed to save service.' });
    }
  }

  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title={service ? 'Edit Service' : 'Add Service'}
      size="lg"
    >
      <form onSubmit={form.onSubmit(handleSubmit)}>
        <Stack>
          <TextInput label="Label" {...form.getInputProps('label')} />
          <Select
            label="Action"
            data={ACTION_OPTIONS}
            searchable
            {...form.getInputProps('action')}
          />
          <TextInput
            label="Target URL"
            placeholder="https://your-app.example.com/webhook"
            {...form.getInputProps('target_url')}
          />
          <div>
            <Text size="sm" fw={500} mb="xs">Custom Headers</Text>
            <HeadersBuilder value={headers} onChange={setHeaders} />
          </div>
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>Cancel</Button>
            <Button type="submit" loading={createService.isPending || updateService.isPending}>
              Save
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export default function ServicesPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const id = Number(projectId);
  const [modalOpened, { open, close }] = useDisclosure();
  const [editingService, setEditingService] = useState<WebhookService | undefined>();

  const { data, isLoading } = useServices(id);
  const updateService = useUpdateService();
  const deleteService = useDeleteService();

  function openAdd() {
    setEditingService(undefined);
    open();
  }

  function openEdit(service: WebhookService) {
    setEditingService(service);
    open();
  }

  function confirmDelete(service: WebhookService) {
    modals.openConfirmModal({
      title: 'Delete service',
      children: <Text size="sm">Delete "{service.label}"?</Text>,
      labels: { confirm: 'Delete', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => deleteService.mutate(service.id),
    });
  }

  if (isLoading) return <Center h={200}><Loader /></Center>;

  const services = data?.results ?? [];

  // Group by action
  const grouped = services.reduce<Record<string, WebhookService[]>>((acc, s) => {
    if (!acc[s.action]) acc[s.action] = [];
    acc[s.action].push(s);
    return acc;
  }, {});

  return (
    <>
      <ServiceModal
        opened={modalOpened}
        onClose={close}
        projectId={id}
        service={editingService}
      />
      <Stack>
        <Group justify="space-between">
          <Title order={2}>Services</Title>
          <Button leftSection={<IconPlus size={16} />} onClick={openAdd}>
            Add service
          </Button>
        </Group>

        {services.length === 0 ? (
          <Text c="dimmed">No services registered yet.</Text>
        ) : (
          <Accordion multiple variant="separated">
            {Object.entries(grouped).map(([action, svcList]) => (
              <Accordion.Item key={action} value={action}>
                <Accordion.Control>
                  <Group gap="xs">
                    <Text ff="monospace" size="sm">{action}</Text>
                    <Badge size="xs" variant="light">{svcList.length}</Badge>
                  </Group>
                </Accordion.Control>
                <Accordion.Panel>
                  <Stack gap="xs">
                    {svcList.map((svc) => (
                      <Card key={svc.id} withBorder radius="sm" p="sm">
                        <Group justify="space-between">
                          <div>
                            <Text size="sm" fw={500}>{svc.label}</Text>
                            <Text size="xs" c="dimmed">{svc.target_url}</Text>
                          </div>
                          <Group gap="xs">
                            <Badge
                              color={svc.active ? 'green' : 'gray'}
                              variant="light"
                              size="xs"
                            >
                              {svc.active ? 'Active' : 'Paused'}
                            </Badge>
                            <Switch
                              checked={svc.active}
                              size="xs"
                              onChange={() =>
                                updateService.mutate({
                                  id: svc.id,
                                  data: { active: !svc.active },
                                })
                              }
                            />
                            <Tooltip label="View logs">
                              <ActionIcon
                                component={Link}
                                to={`/services/${svc.id}/logs`}
                                variant="subtle"
                              >
                                <IconList size={14} />
                              </ActionIcon>
                            </Tooltip>
                            <Tooltip label="Edit">
                              <ActionIcon variant="subtle" onClick={() => openEdit(svc)}>
                                <IconPencil size={14} />
                              </ActionIcon>
                            </Tooltip>
                            <Tooltip label="Delete">
                              <ActionIcon
                                variant="subtle"
                                color="red"
                                onClick={() => confirmDelete(svc)}
                              >
                                <IconTrash size={14} />
                              </ActionIcon>
                            </Tooltip>
                          </Group>
                        </Group>
                      </Card>
                    ))}
                  </Stack>
                </Accordion.Panel>
              </Accordion.Item>
            ))}
          </Accordion>
        )}
      </Stack>
    </>
  );
}
