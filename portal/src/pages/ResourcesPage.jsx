import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { listResources } from '../api/client';

export default function ResourcesPage() {
  const [resources, setResources] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState({});

  useEffect(() => { load(); }, [filters]);

  async function load() {
    setLoading(true);
    try {
      const data = await listResources(filters);
      setResources(data.items || []);
      setTotal(data.total);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <header className="page-header">
        <h2>Resources ({total})</h2>
        <Link to="/resources/new" className="btn-primary">+ Create</Link>
      </header>

      <div style={{ display: 'flex', gap: 12, marginBottom: 20 }}>
        <select onChange={(e) => setFilters({ ...filters, kind: e.target.value || undefined })}
          style={{ width: 'auto' }}>
          <option value="">All Kinds</option>
          <option value="KubernetesCluster">Cluster</option>
          <option value="Database">Database</option>
          <option value="Network">Network</option>
          <option value="Storage">Storage</option>
        </select>
        <select onChange={(e) => setFilters({ ...filters, environment: e.target.value || undefined })}
          style={{ width: 'auto' }}>
          <option value="">All Environments</option>
          <option value="production">Production</option>
          <option value="staging">Staging</option>
          <option value="development">Development</option>
        </select>
        <select onChange={(e) => setFilters({ ...filters, status: e.target.value || undefined })}
          style={{ width: 'auto' }}>
          <option value="">All Statuses</option>
          <option value="ready">Ready</option>
          <option value="validated">Validated</option>
          <option value="approved">Approved</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {loading ? (
        <div className="loading">Loading...</div>
      ) : resources.length === 0 ? (
        <p className="empty-state">No resources match your filters.</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>ID</th><th>Kind</th><th>Team</th>
              <th>Environment</th><th>Region</th><th>Size</th><th>Status</th>
            </tr>
          </thead>
          <tbody>
            {resources.map((r) => (
              <tr key={r.id}>
                <td><Link to={`/resources/${r.id}`}>{r.id}</Link></td>
                <td>{r.kind}</td>
                <td>{r.team}</td>
                <td>{r.environment}</td>
                <td>{r.region}</td>
                <td>{r.size}</td>
                <td><span className={`badge badge-${statusColor(r.status)}`}>{r.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function statusColor(s) {
  const m = { ready:'success', provisioning:'info', bootstrapping:'info',
    validated:'warning', approved:'warning', failed:'danger', deleted:'neutral' };
  return m[s] || 'neutral';
}
