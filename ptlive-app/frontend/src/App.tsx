import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { LeaderboardPage } from "./pages/LeaderboardPage";
import { PlayerByMlbamPage, PlayerCardDetailPage } from "./pages/PlayerCardDetailPage";
import { PlayerCardsPage } from "./pages/PlayerCardsPage";
import { ProjectionsPage } from "./pages/ProjectionsPage";
import { H2hMatchupPage } from "./pages/H2hMatchupPage";
import { RosterPage } from "./pages/RosterPage";
import { SyncPage } from "./pages/SyncPage";
import { TeamDetailPage } from "./pages/TeamDetailPage";
import { TeamsPage } from "./pages/TeamsPage";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/teams" replace />} />
        <Route path="teams" element={<TeamsPage />} />
        <Route path="teams/:teamId" element={<TeamDetailPage />} />
        <Route path="player-cards" element={<PlayerCardsPage />} />
        <Route path="player-cards/:cardId" element={<PlayerCardDetailPage />} />
        <Route path="players/:mlbamId" element={<PlayerByMlbamPage />} />
        <Route path="roster" element={<RosterPage />} />
        <Route path="h2h" element={<H2hMatchupPage />} />
        <Route path="leaderboard" element={<LeaderboardPage />} />
        <Route path="projections" element={<ProjectionsPage />} />
        <Route path="sync" element={<SyncPage />} />
      </Route>
    </Routes>
  );
}
