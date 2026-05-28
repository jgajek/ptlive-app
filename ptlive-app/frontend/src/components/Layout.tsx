import { NavLink, Outlet } from "react-router-dom";

export function Layout() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          PT <span>Live</span>
        </div>
        <nav>
          <NavLink to="/leaderboard" className={({ isActive }) => (isActive ? "active" : "")}>
            Leaderboard
          </NavLink>
          <NavLink to="/roster" className={({ isActive }) => (isActive ? "active" : "")}>
            Roster Builder
          </NavLink>
          <NavLink to="/h2h" className={({ isActive }) => (isActive ? "active" : "")}>
            H2H Matchup
          </NavLink>
          <NavLink to="/teams" className={({ isActive }) => (isActive ? "active" : "")}>
            MLB Standings
          </NavLink>
          <NavLink to="/player-cards" className={({ isActive }) => (isActive ? "active" : "")}>
            Card Database
          </NavLink>
          <NavLink to="/projections" className={({ isActive }) => (isActive ? "active" : "")}>
            Projections
          </NavLink>
          <NavLink to="/sync" className={({ isActive }) => (isActive ? "active" : "")}>
            Sync
          </NavLink>
        </nav>
      </aside>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
