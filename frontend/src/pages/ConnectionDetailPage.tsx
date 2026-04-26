import { useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Title,
  TextInput,
  PasswordInput,
  Button,
  Stack,
  SegmentedControl,
  Paper,
  Group,
  Loader,
  Center,
} from '@mantine/core';
import { useForm } from '@mantine/form';
import { notifications } from '@mantine/notifications';
import { useConnection, useUpdateConnection, useValidateConnection } from '../api/hooks';

export default function ConnectionDetailPage() {
  const { connectionId } = useParams<{ connectionId: string }>();
  const id = Number(connectionId);
  const navigate = useNavigate();
  const { data: conn, isLoading } = useConnection(id);
  const updateConn = useUpdateConnection(id);
  const validateConn = useValidateConnection();

  const form = useForm({
    initialValues: {
      label: '',
      server: 'global' as 'global' | 'eu' | 'custom',
      custom_url: '',
      api_key: '',
    },
  });

  useEffect(() => {
    if (conn) {
      form.setValues({
        label: conn.label,
        server: conn.server,
        custom_url: conn.custom_url ?? '',
        api_key: '',
      });
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conn?.id]);

  async function handleSubmit(values: typeof form.values) {
    const payload: Record<string, string> = {
      label: values.label,
      server: values.server,
      custom_url: values.custom_url,
    };
    if (values.api_key) payload.api_key = values.api_key;

    try {
      await updateConn.mutateAsync(payload);
      await validateConn.mutateAsync(id);
      notifications.show({ color: 'green', message: 'Connection updated and validated.' });
      navigate('/connections');
    } catch {
      notifications.show({ color: 'red', message: 'Failed to update connection.' });
    }
  }

  if (isLoading) return <Center h={200}><Loader /></Center>;

  return (
    <Stack maw={500}>
      <Title order={2}>Edit Connection</Title>
      <Paper withBorder p="lg" radius="md">
        <form onSubmit={form.onSubmit(handleSubmit)}>
          <Stack>
            <TextInput label="Label" {...form.getInputProps('label')} />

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
              <TextInput label="Custom URL" {...form.getInputProps('custom_url')} />
            )}

            <PasswordInput
              label="API Key"
              placeholder="Leave blank to keep current key"
              {...form.getInputProps('api_key')}
            />

            <Group justify="flex-end" mt="sm">
              <Button variant="default" onClick={() => navigate('/connections')}>
                Cancel
              </Button>
              <Button type="submit" loading={updateConn.isPending || validateConn.isPending}>
                Test &amp; Save
              </Button>
            </Group>
          </Stack>
        </form>
      </Paper>
    </Stack>
  );
}
