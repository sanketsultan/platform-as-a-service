import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { createResource } from '../api/client';

const KINDS = ['KubernetesCluster', 'Database', 'Network', 'Storage'];
const ENVS = ['production', 'staging', 'development'];
const SIZES = ['small', 'medium', 'large', 'xlarge'];
const REGIONS = ['us-east-1', 'us-west-2', 'eu-west-1', 'eu-central-1', 'ap-southeast-1'];

export default function CreateResourcePage() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    kind: 'Database', team: '', environment: 'development',
    region: 'us-east-1', size: 'medium', cost_center: '', ttl_hours: '72',
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const update = (field, value) => setForm({ ...form, [field]: value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const payload = {
        kind: form.kind,
        team: form.team,
        environment: form.environment,
        region: form.region,
        size: form.size,
        spec: {},
        metadata: {},
      };
      if (form.cost_center) payload.metadata.cost_center = form.cost_center;
      if (form.environment !== 'production' && form.ttl_hours) {
        payload.metadata.ttl_hours = parseInt(form.ttl_hours, 10);
      }
      const result = await createResource(payload);
      navigate(`/resources/${result.id}`);
    } catch (err) {
      setError(typeof err.message === 'string' ? err.message : JSON.stringify(err.message));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h2 style={{ marginBottom: 24 }}>Create Resource</h2>
      <form onSubmit={handleSubmit} style={{
        maxWidth: 500, display: 'flex', flexDirection: 'column', gap: 16,
        background: 'var(--color-surface)', padding: 28,
        borderRadius: 'var(--radius-lg)', border: '1px solid var(--color-border)',
      }}>
        {error && <div className="error-message">{error}</div>}

        <div className="form-group">
          <label>Kind</label>
          <select value={form.kind} onChange={(e) => update('kind', e.target.value)}>
            {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>
        <div className="form-group">
          <label>Team</label>
          <input value={form.team} onChange={(e) => update('team', e.target.value)}
            placeholder="payments" required />
        </div>
        <div className="form-group">
          <label>Environment</label>
          <select value={form.environment} onChange={(e) => update('environment', e.target.value)}>
            {ENVS.map((e) => <option key={e} value={e}>{e}</option>)}
          </select>
        </div>
        <div className="form-group">
          <label>Region</label>
          <select value={form.region} onChange={(e) => update('region', e.target.value)}>
            {REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </div>
        <div className="form-group">
          <label>Size</label>
          <select value={form.size} onChange={(e) => update('size', e.target.value)}>
            {SIZES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        {form.environment === 'production' && (
          <div className="form-group">
            <label>Cost Center (required for production)</label>
            <input value={form.cost_center} onChange={(e) => update('cost_center', e.target.value)}
              placeholder="eng-001" required />
          </div>
        )}
        {form.environment !== 'production' && (
          <div className="form-group">
            <label>TTL (hours)</label>
            <input type="number" value={form.ttl_hours}
              onChange={(e) => update('ttl_hours', e.target.value)} min="1" max="720" />
          </div>
        )}

        <button type="submit" className="btn-primary" disabled={loading}
          style={{ padding: 12, fontSize: 15, marginTop: 8 }}>
          {loading ? 'Creating...' : 'Create Resource'}
        </button>
      </form>
    </div>
  );
}
