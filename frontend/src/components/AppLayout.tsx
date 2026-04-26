import { Outlet, Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AppShell,
  Burger,
  Group,
  NavLink,
  Text,
  ActionIcon,
  Tooltip,
} from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import {
  IconDashboard,
  IconPlugConnected,
  IconList,
  IconLogout,
} from '@tabler/icons-react';
import { useAuthStore } from '../store/auth';

const navItems = [
  { path: '/', label: 'Dashboard', icon: IconDashboard },
  { path: '/connections', label: 'Connections', icon: IconPlugConnected },
  { path: '/logs', label: 'Logs', icon: IconList },
];

export default function AppLayout() {
  const [opened, { toggle }] = useDisclosure();
  const location = useLocation();
  const navigate = useNavigate();
  const clearTokens = useAuthStore((s) => s.clearTokens);

  function handleLogout() {
    clearTokens();
    navigate('/login');
  }

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 220, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group>
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <Text fw={700} size="lg">KoboHooks</Text>
          </Group>
          <Tooltip label="Logout">
            <ActionIcon variant="subtle" onClick={handleLogout} color="gray">
              <IconLogout size={18} />
            </ActionIcon>
          </Tooltip>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        {navItems.map(({ path, label, icon: Icon }) => (
          <NavLink
            key={path}
            component={Link}
            to={path}
            label={label}
            leftSection={<Icon size={16} />}
            active={location.pathname === path}
            mb={4}
          />
        ))}
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
