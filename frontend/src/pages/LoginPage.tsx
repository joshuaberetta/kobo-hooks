import { useNavigate } from 'react-router-dom';
import {
  Container,
  Paper,
  Title,
  TextInput,
  PasswordInput,
  Button,
  Stack,
  Text,
} from '@mantine/core';
import { useForm } from '@mantine/form';
import { notifications } from '@mantine/notifications';
import axios from 'axios';
import { useAuthStore } from '../store/auth';

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export default function LoginPage() {
  const navigate = useNavigate();
  const setTokens = useAuthStore((s) => s.setTokens);

  const form = useForm({
    initialValues: { username: '', password: '' },
    validate: {
      username: (v) => (!v ? 'Username is required' : null),
      password: (v) => (!v ? 'Password is required' : null),
    },
  });

  async function handleSubmit(values: { username: string; password: string }) {
    try {
      const resp = await axios.post(`${BASE_URL}/api/auth/token/`, values);
      setTokens(resp.data.access, resp.data.refresh);
      navigate('/');
    } catch {
      notifications.show({
        color: 'red',
        title: 'Login failed',
        message: 'Invalid username or password.',
      });
    }
  }

  return (
    <Container size={420} mt={80}>
      <Title ta="center" mb="sm">KoboHooks</Title>
      <Text c="dimmed" size="sm" ta="center" mb="xl">
        Webhook delivery for KoboToolbox forms
      </Text>
      <Paper withBorder shadow="sm" p="xl" radius="md">
        <form onSubmit={form.onSubmit(handleSubmit)}>
          <Stack>
            <TextInput
              label="Username"
              placeholder="username"
              {...form.getInputProps('username')}
            />
            <PasswordInput
              label="Password"
              placeholder="••••••••"
              {...form.getInputProps('password')}
            />
            <Button type="submit" fullWidth mt="sm">
              Sign in
            </Button>
          </Stack>
        </form>
      </Paper>
    </Container>
  );
}
