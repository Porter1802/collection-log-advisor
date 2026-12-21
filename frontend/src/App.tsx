import { Route, Routes } from "react-router";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import Activities from "./pages/Activities";
import SlotsPage from "./pages/SlotsPage";
import StatsPage from "./pages/StatsPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/browse" element={<Activities />} />
        <Route path="/rsn/:rsn" element={<Activities />} />
        <Route path="/rsn/:rsn/slots" element={<SlotsPage />} />
        <Route path="/rsn/:rsn/stats" element={<StatsPage />} />
        <Route path="/rsn/:rsn/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}
