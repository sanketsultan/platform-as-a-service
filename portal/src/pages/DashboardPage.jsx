import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { listResources } from '../api/client';
import './DashboardPage.css';

export default function DashboardPage() {
  const [stats, setStats] = useState(null);
  const [recentResources, setRecentResources] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDashboard();
  }, []);

  async function loadDashboard() {
    try {
      const data = await listResources();
      const items = data.items || [];

      setStats({
        total: data.total,
        ready: items.filter((r) => r.status === 'ready').length,
        provisioning: items.filter((r) =>
          ['provisioning', 'bootstrapping', 'validated', 'approved'].includes(r.status)
        ).length,
        failed: items.filter((r) => r.status === 'failed').length,
      });

      setRecentResources(items.slice(0, 5));
    } catch (err) {
      console.error('Failed to load dashboard:', err);
    } finally {
      setLoading(false);
    }
  }

  if (loading) return <div className="loading">Loading...</div>;

  return (
    <div className="dashboard">
      <header className="page-header">
        <h2>Dashboard</h2>
        <Link to="/resources/new" className="btn-primary">
          + Create Resource
        </Link>
      </header>

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-value">{stats?.total || 0}</div>
          <div className="stat-label">Total Resources</div>
        </div>
        <div className="stat-card stat-success">
          <div className="stat-value">{stats?.ready || 0}</div>
          <div className="stat-label">Ready</div>
        </div>
        <div className="stat-card stat-warning">
          <div className="stat-value">{stats?.provisioning || 0}</div>
          <div className="stat-label">In Progress</div>
        </div>
        <div className="stat-card stat-danger">
          <div className="stat-value">{stats?.failed || 0}</div>
          <div className="stat-label">Failed</div>
        </div>
      </div>

      <section className="section">
        <h3>Recent Resources</h3>
        {recentResources.length === 0 ? (
          <p className="empty-state">
            No resources yet. <Link to="/resources/new">Create your first resource</Link>
          </p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Kind</th>
                <th>Team</th>
                <th>Environment</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {recentResources.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link to={`/resources/${r.id}`}>{r.id}</Link>
                  </td>
                  <td>{r.kind}</td>
                  <td>{r.team}</td>
                  <td>{r.environment}</td>
                  <td>
                    <span className={`badge badge-${statusColor(r.status)}`}>{r.status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

function statusColor(status) {
  const map = {
    ready: 'success',
    provisioning: 'info',
    bootstrapping: 'info',
    validated: 'warning',
    approved: 'warning',
    failed: 'danger',
    deleted: 'neutral',
    decommissioning: 'neutral',
  };
  return map[status] || 'neutral';
}
