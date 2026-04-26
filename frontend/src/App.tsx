import { Routes, Route } from 'react-router-dom';
import AuthGuard from './router/AuthGuard';
import AppLayout from './components/AppLayout';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import ConnectionsPage from './pages/ConnectionsPage';
import NewConnectionPage from './pages/NewConnectionPage';
import ConnectionDetailPage from './pages/ConnectionDetailPage';
import ProjectsPage from './pages/ProjectsPage';
import ProjectDetailPage from './pages/ProjectDetailPage';
import ServicesPage from './pages/ServicesPage';
import LogsPage from './pages/LogsPage';
import ServiceLogsPage from './pages/ServiceLogsPage';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route element={<AuthGuard />}>
        <Route element={<AppLayout />}>
          <Route path="/" element={<DashboardPage />} />

          <Route path="/connections" element={<ConnectionsPage />} />
          <Route path="/connections/new" element={<NewConnectionPage />} />
          <Route path="/connections/:connectionId" element={<ConnectionDetailPage />} />
          <Route path="/connections/:connectionId/projects" element={<ProjectsPage />} />

          <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
          <Route path="/projects/:projectId/services" element={<ServicesPage />} />

          <Route path="/logs" element={<LogsPage />} />
          <Route path="/services/:serviceId/logs" element={<ServiceLogsPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
