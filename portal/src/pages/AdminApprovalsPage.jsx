import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { listPendingApprovals, approveResource, rejectResource } from '../api/client';

export default function AdminApprovalsPage() {
  const [pending, setPending] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState('');
  const [rejectId, setRejectId] = useState(null);
  const [rejectReason, setRejectReason] = useState('');

  useEffect(() => { load(); }, []);

  async function load() {
    try {
      const data = await listPendingApprovals();
      setPending(data.items || []);
    } catch (err) { console.error(err); }
    finally { setLoading(false); }
  }

  async function handleApprove(id) {
    setActionLoading(id);
    try { await approveResource(id); await load(); }
    catch (err) { alert(err.message); }
    finally { setActionLoading(''); }
  }

  async function handleReject(id) {
    if (!rejectReason.trim()) { alert('Provide a reason'); return; }
    setActionLoading(id);
    try { await rejectResource(id, rejectReason); setRejectId(null); setRejectReason(''); await load(); }
    catch (err) { alert(err.message); }
    finally { setActionLoading(''); }
  }

  if (loading) return <div className="loading">Loading...</div>;

  return (
    <div>
      <header className="page-header"><h2>Approval Queue ({pending.length})</h2></header>
      {pending.length === 0 ? (
        <p className="empty-state">No resources waiting for approval.</p>
      ) : (
        <div style={{ display:'flex', flexDirection:'column', gap:16 }}>
          {pending.map((r) => (
            <div key={r.id} style={{ background:'var(--color-surface)', border:'1px solid var(--color-border)', borderRadius:'var(--radius-lg)', padding:20 }}>
              <div style={{ display:'flex', justifyContent:'space-between', alignItems:'start' }}>
                <div>
                  <h3 style={{ fontSize:16, marginBottom:4 }}>
                    <Link to={`/resources/${r.id}`}>{r.kind}</Link>
                    <span style={{ fontSize:13, color:'var(--color-text-secondary)', marginLeft:8 }}>{r.id}</span>
                  </h3>
                  <div style={{ fontSize:13, color:'var(--color-text-secondary)', display:'flex', gap:16 }}>
                    <span>Team: <strong>{r.team}</strong></span>
                    <span>Env: <strong>{r.environment}</strong></span>
                    <span>Size: {r.size}</span>
                    <span>Region: {r.region}</span>
                  </div>
                </div>
                <div style={{ display:'flex', gap:8 }}>
                  <button className="btn-primary" onClick={() => handleApprove(r.id)} disabled={actionLoading === r.id}>Approve</button>
                  <button className="btn-danger" onClick={() => setRejectId(r.id)} disabled={actionLoading === r.id}>Reject</button>
                </div>
              </div>
              {rejectId === r.id && (
                <div style={{ marginTop:12, display:'flex', gap:8 }}>
                  <input placeholder="Reason for rejection..." value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} style={{ flex:1 }} />
                  <button className="btn-danger" onClick={() => handleReject(r.id)}>Confirm</button>
                  <button className="btn-outline" onClick={() => { setRejectId(null); setRejectReason(''); }}>Cancel</button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
