import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { login } from '../api/client';
import './LoginPage.css';

export default function LoginPage() {
  const [user, setUser] = useState('');
  const [team, setTeam] = useState('');
  const [role, setRole] = useState('user');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await login(user, team, [role]);
      navigate('/');
    } catch (err) {
      setError(err.message || 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-header">
          <h1>Platform</h1>
          <p>Sign in to manage your infrastructure</p>
        </div>
        <form onSubmit={handleSubmit} className="login-form">
          {error && <div className="error-message">{error}</div>}
          <div className="form-group">
            <label htmlFor="user">Username</label>
            <input id="user" type="text" value={user}
              onChange={(e) => setUser(e.target.value)} placeholder="john.doe" required />
          </div>
          <div className="form-group">
            <label htmlFor="team">Team</label>
            <input id="team" type="text" value={team}
              onChange={(e) => setTeam(e.target.value)} placeholder="payments" required />
          </div>
          <div className="form-group">
            <label htmlFor="role">Role</label>
            <select id="role" value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="user">User</option>
              <option value="admin">Admin</option>
              <option value="platform-admin">Platform Admin</option>
            </select>
            <small style={{color:'var(--color-text-secondary)', marginTop: 4}}>
              User = own team only | Admin = approve + all teams | Platform Admin = full access
            </small>
          </div>
          <button type="submit" className="btn-primary login-btn" disabled={loading}>
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>
      </div>
    </div>
  );
}
