import { Routes, Route, Navigate } from 'react-router-dom';
import { isAuthenticated, isAdmin, isPlatformAdmin } from './api/client';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import ResourcesPage from './pages/ResourcesPage';
import ResourceDetailPage from './pages/ResourceDetailPage';
import CreateResourcePage from './pages/CreateResourcePage';
import OperationsPage from './pages/OperationsPage';
import AdminApprovalsPage from './pages/AdminApprovalsPage';

function ProtectedRoute({ children }) {
  if (!isAuthenticated()) return <Navigate to="/login" replace />;
  return children;
}

function AdminRoute({ children }) {
  if (!isAuthenticated()) return <Navigate to="/login" replace />;
  if (!isAdmin()) return <Navigate to="/" replace />;
  return children;
}

function PlatformAdminRoute({ children }) {
  if (!isAuthenticated()) return <Navigate to="/login" replace />;
  if (!isPlatformAdmin()) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<ProtectedRoute><Layout /></ProtectedRoute>}>
        <Route index element={<DashboardPage />} />
        <Route path="resources" element={<ResourcesPage />} />
        <Route path="resources/new" element={<CreateResourcePage />} />
        <Route path="resources/:id" element={<ResourceDetailPage />} />
        <Route path="approvals" element={<AdminRoute><AdminApprovalsPage /></AdminRoute>} />
        <Route path="operations" element={<PlatformAdminRoute><OperationsPage /></PlatformAdminRoute>} />
      </Route>
    </Routes>
  );
}
