import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  getResource, approveResource, provisionResource,
  deleteResource, getCompliance, getEvents
} from '../api/client';

export default function ResourceDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [resource, setResource] = useState(null);
  const [compliance, setCompliance] = useState(null);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState('');

  useEffect(() => { load(); }, [id]);

  async function load() {
    try {
      const [res, comp, evts] = await Promise.all([
        getResource(id),
        getCompliance(id).catch(() => null),
        getEvents(id).catch(() => ({ events: [] })),
      ]);
      setResource(res);
      setCompliance(comp);
      setEvents(evts.events || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }

  async function handleAction(action) {
    setActionLoading(action);
    try {
      if (action === 'approve') await approveResource(id);
      else if (action === 'provision') await provisionResource(id);
      else if (action === 'delete') await deleteResource(id);
      await load();
    } catch (err) {
      alert(err.message);
    } finally {
      setActionLoading('');
    }
  }

  if (loading) return <div className="loading">Loading...</div>;
  if (!resource) return <p>Resource not found.</p>;

  return (
    <div>
      <header className="page-header">
        <h2>{resource.kind}: {resource.id}</h2>
        <div style={{ display: 'flex', gap: 8 }}>
          {resource.status === 'validated' && (
            <button className="btn-primary" onClick={() => handleAction('approve')}
              disabled={!!actionLoading}>
              {actionLoading === 'approve' ? '...' : 'Approve'}
            </button>
          )}
          {resource.status === 'approved' && (
            <button className="btn-primary" onClick={() => handleAction('provision')}
              disabled={!!actionLoading}>
              {actionLoading === 'provision' ? '...' : 'Provision'}
            </button>
          )}
          {['ready', 'failed'].includes(resource.status) && (
            <button className="btn-danger" onClick={() => handleAction('delete')}
              disabled={!!actionLoading}>
              {actionLoading === 'delete' ? '...' : 'Decommission'}
            </button>
          )}
        </div>
      </header>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        <InfoCard title="Details" items={[
          ['Status', resource.status],
          ['Team', resource.team],
          ['Environment', resource.environment],
          ['Region', resource.region],
          ['Size', resource.size],
          ['Created', new Date(resource.created_at).toLocaleString()],
          ['Ready', resource.ready_at ? new Date(resource.ready_at).toLocaleString() : '—'],
        ]} />

        <InfoCard title="Well-Architected" items={
          Object.entries(resource.well_architected || {}).map(([k, v]) => [
            k.replace(/_/g, ' '), v
          ])
        } />
      </div>

      {compliance && (
        <section className="section" style={{ marginTop: 24 }}>
          <h3>Compliance: {compliance.overall_status}</h3>
          <table className="table" style={{ marginTop: 12 }}>
            <thead><tr><th>Pillar</th><th>Status</th><th>Checks</th></tr></thead>
            <tbody>
              {Object.entries(compliance.pillars || {}).map(([name, info]) => (
                <tr key={name}>
                  <td>{name.replace(/_/g, ' ')}</td>
                  <td><span className={`badge badge-${info.status === 'compliant' ? 'success' : 'warning'}`}>
                    {info.status}</span></td>
                  <td>{info.checks_passed}/{info.checks_total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="section" style={{ marginTop: 24 }}>
        <h3>Events ({events.length})</h3>
        <table className="table" style={{ marginTop: 12 }}>
          <thead><tr><th>Time</th><th>Event</th><th>Actor</th></tr></thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id}>
                <td style={{ fontFamily: 'var(--font-mono)', fontSize: 12 }}>
                  {new Date(e.timestamp).toLocaleString()}
                </td>
                <td>{e.type}</td>
                <td>{e.actor}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

function InfoCard({ title, items }) {
  return (
    <div style={{
      background: 'var(--color-surface)', border: '1px solid var(--color-border)',
      borderRadius: 'var(--radius-lg)', padding: 20,
    }}>
      <h3 style={{ fontSize: 14, marginBottom: 12, color: 'var(--color-text-secondary)' }}>{title}</h3>
      <dl style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px 16px' }}>
        {items.map(([label, value]) => (
          <div key={label}>
            <dt style={{ fontSize: 12, color: 'var(--color-text-secondary)' }}>{label}</dt>
            <dd style={{ fontSize: 14, fontWeight: 500 }}>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
