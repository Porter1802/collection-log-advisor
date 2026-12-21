import { Route, Routes } from "react-router";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import Tonight from "./pages/Tonight";
import Chase from "./pages/Chase";
import Activities from "./pages/Activities";
import Slots from "./pages/Slots";
import Stats from "./pages/Stats";
import Friends from "./pages/Friends";
import Settings from "./pages/Settings";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/browse" element={<Activities />} />
        <Route path="/rsn/:rsn" element={<Tonight />} />
        <Route path="/rsn/:rsn/chase" element={<Chase />} />
        <Route path="/rsn/:rsn/activities" element={<Activities />} />
        <Route path="/rsn/:rsn/slots" element={<Slots />} />
        <Route path="/rsn/:rsn/stats" element={<Stats />} />
        <Route path="/rsn/:rsn/friends" element={<Friends />} />
        <Route path="/rsn/:rsn/settings" element={<Settings />} />
        <Route path="*" element={<p className="empty">There's no page here.</p>} />
      </Route>
    </Routes>
  );
}
