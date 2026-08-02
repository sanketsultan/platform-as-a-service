import { Outlet, NavLink, useNavigate } from 'react-router-dom';
import { logout } from '../api/client';
import './Layout.css';

export default function Layout() {
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="sidebar-header">
          <h1 className="logo">Platform</h1>
          <span className="logo-badge">PaaS</span>
        </div>
        <nav className="nav">
          <NavLink to="/" end className="nav-link">
            <span className="nav-icon">⊞</span> Dashboard
          </NavLink>
          <NavLink to="/resources" className="nav-link">
            <span className="nav-icon">☰</span> Resources
          </NavLink>
          <NavLink to="/resources/new" className="nav-link">
            <span className="nav-icon">+</span> Create
          </NavLink>
          <NavLink to="/operations" className="nav-link">
            <span className="nav-icon">⚙</span> Operations
          </NavLink>
        </nav>
        <div className="sidebar-footer">
          <button className="btn-outline" onClick={handleLogout}>
            Sign Out
          </button>
        </div>
      </aside>
      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
