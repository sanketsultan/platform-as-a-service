import { Outlet, NavLink, useNavigate } from 'react-router-dom';
import { logout, getUser, isAdmin, isPlatformAdmin } from '../api/client';
import './Layout.css';

export default function Layout() {
  const navigate = useNavigate();
  const user = getUser();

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
            <span className="nav-icon">&#8862;</span> Dashboard
          </NavLink>
          <NavLink to="/resources" className="nav-link">
            <span className="nav-icon">&#9776;</span> Resources
          </NavLink>
          <NavLink to="/resources/new" className="nav-link">
            <span className="nav-icon">+</span> Create
          </NavLink>
          {isAdmin() && (
            <NavLink to="/approvals" className="nav-link">
              <span className="nav-icon">&#10003;</span> Approvals
            </NavLink>
          )}
          {isPlatformAdmin() && (
            <NavLink to="/operations" className="nav-link">
              <span className="nav-icon">&#9881;</span> Operations
            </NavLink>
          )}
        </nav>
        <div className="sidebar-footer">
          {user && (
            <div style={{fontSize:12, color:'var(--color-text-secondary)', marginBottom:8}}>
              <div>{user.user} ({user.team})</div>
              <div style={{textTransform:'capitalize'}}>{user.roles?.[0]}</div>
            </div>
          )}
          <button className="btn-outline" onClick={handleLogout}>Sign Out</button>
        </div>
      </aside>
      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
