import { Route, Routes } from "react-router";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import Activities from "./pages/Activities";
import Slots from "./pages/Slots";
import Stats from "./pages/Stats";
import Settings from "./pages/Settings";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/browse" element={<Activities />} />
        <Route path="/rsn/:rsn" element={<Activities />} />
        <Route path="/rsn/:rsn/slots" element={<Slots />} />
        <Route path="/rsn/:rsn/stats" element={<Stats />} />
        <Route path="/rsn/:rsn/settings" element={<Settings />} />
      </Route>
    </Routes>
  );
}
