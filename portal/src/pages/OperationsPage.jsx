import { useState, useEffect } from 'react';
import { listOperations, runOperation, runAllOperations } from '../api/client';

export default function OperationsPage() {
  const [operations, setOperations] = useState([]);
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => { load(); }, []);

  async function load() {
    try {
      const ops = await listOperations();
      setOperations(ops);
    } catch (err) {
      console.error(err);
    }
  }

  async function handleRun(name) {
    setLoading(true);
    try {
      const result = await runOperation(name);
      setResults(result);
    } catch (err) {
      alert(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleRunAll() {
    setLoading(true);
    try {
      const result = await runAllOperations();
      setResults(result);
    } catch (err) {
      alert(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <header className="page-header">
        <h2>Operations</h2>
        <button className="btn-primary" onClick={handleRunAll} disabled={loading}>
          {loading ? 'Running...' : 'Run All'}
        </button>
      </header>

      <table className="table">
        <thead>
          <tr><th>Operation</th><th>Description</th><th>Schedule</th><th>Action</th></tr>
        </thead>
        <tbody>
          {operations.map((op) => (
            <tr key={op.name}>
              <td style={{ fontFamily: 'var(--font-mono)' }}>{op.name}</td>
              <td>{op.description}</td>
              <td><code>{op.schedule}</code></td>
              <td>
                <button className="btn-outline" onClick={() => handleRun(op.name)}
                  disabled={loading}>
                  Run
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {results && (
        <section className="section" style={{ marginTop: 24 }}>
          <h3>Results</h3>
          <pre style={{
            background: 'var(--color-surface)', padding: 16,
            borderRadius: 'var(--radius)', fontSize: 13,
            overflow: 'auto', maxHeight: 400,
            border: '1px solid var(--color-border)',
          }}>
            {JSON.stringify(results, null, 2)}
          </pre>
        </section>
      )}
    </div>
  );
}
