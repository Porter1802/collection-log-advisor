import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import ActivitiesPage from "./pages/ActivitiesPage";
import SlotsPage from "./pages/SlotsPage";
import StatsPage from "./pages/StatsPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/browse" element={<ActivitiesPage />} />
        <Route path="/rsn/:rsn" element={<ActivitiesPage />} />
        <Route path="/rsn/:rsn/slots" element={<SlotsPage />} />
        <Route path="/rsn/:rsn/stats" element={<StatsPage />} />
        <Route path="/rsn/:rsn/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}
