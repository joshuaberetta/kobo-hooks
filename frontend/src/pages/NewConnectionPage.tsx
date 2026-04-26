import { useNavigate } from 'react-router-dom';
import {
  Title,
  TextInput,
  PasswordInput,
  Button,
  Stack,
  SegmentedControl,
  Paper,
  Group,
} from '@mantine/core';
import { useForm } from '@mantine/form';
import { notifications } from '@mantine/notifications';
import { useCreateConnection, useValidateConnection } from '../api/hooks';

export default function NewConnectionPage() {
  const navigate = useNavigate();
  const createConn = useCreateConnection();
  const validateConn = useValidateConnection();

  const form = useForm({
    initialValues: {
      label: '',
      server: 'global' as 'global' | 'eu' | 'custom',
      custom_url: '',
      api_key: '',
    },
    validate: {
      label: (v) => (!v ? 'Label is required' : null),
      api_key: (v) => (!v ? 'API key is required' : null),
      custom_url: (v, values) =>
        values.server === 'custom' && !v ? 'URL is required for custom server' : null,
    },
  });

  async function handleSubmit(values: typeof form.values) {
    try {
      const conn = await createConn.mutateAsync(values);
      await validateConn.mutateAsync(conn.id);
      notifications.show({ color: 'green', message: 'Connection created and validated.' });
      navigate('/connections');
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        'Failed to create connection.';
      notifications.show({ color: 'red', message: msg });
    }
  }

  return (
    <Stack maw={500}>
      <Title order={2}>New Connection</Title>
      <Paper withBorder p="lg" radius="md">
        <form onSubmit={form.onSubmit(handleSubmit)}>
          <Stack>
            <TextInput label="Label" placeholder="My Kobo account" {...form.getInputProps('label')} />

            <div>
              <div style={{ marginBottom: 4, fontSize: 14, fontWeight: 500 }}>Server</div>
              <SegmentedControl
                data={[
                  { label: 'Global', value: 'global' },
                  { label: 'EU', value: 'eu' },
                  { label: 'Custom', value: 'custom' },
                ]}
                {...form.getInputProps('server')}
              />
            </div>

            {form.values.server === 'custom' && (
              <TextInput
                label="Custom URL"
                placeholder="https://your-kobo-instance.org"
                {...form.getInputProps('custom_url')}
              />
            )}

            <PasswordInput
              label="API Key"
              placeholder="Your Kobo API key"
              {...form.getInputProps('api_key')}
            />

            <Group justify="flex-end" mt="sm">
              <Button variant="default" onClick={() => navigate('/connections')}>
                Cancel
              </Button>
              <Button type="submit" loading={createConn.isPending || validateConn.isPending}>
                Test &amp; Save
              </Button>
            </Group>
          </Stack>
        </form>
      </Paper>
    </Stack>
  );
}
