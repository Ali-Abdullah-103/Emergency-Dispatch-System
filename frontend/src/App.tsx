import { Route, Routes } from "react-router-dom";
import { useEventStream } from "./api/useEvents";
import { Layout } from "./components/Layout";
import { ConcurrencyLabPage } from "./pages/ConcurrencyLabPage";
import { DispatchConsolePage } from "./pages/DispatchConsolePage";
import { FleetQueuePage } from "./pages/FleetQueuePage";
import { LiveMapPage } from "./pages/LiveMapPage";
import { RulesLabPage } from "./pages/RulesLabPage";

export function App() {
  const { status, servedFlashes } = useEventStream();

  return (
    <Layout wsStatus={status}>
      <Routes>
        <Route path="/" element={<DispatchConsolePage />} />
        <Route path="/map" element={<LiveMapPage />} />
        <Route
          path="/fleet"
          element={<FleetQueuePage servedFlashes={servedFlashes} />}
        />
        <Route path="/rules" element={<RulesLabPage />} />
        <Route path="/concurrency" element={<ConcurrencyLabPage />} />
      </Routes>
    </Layout>
  );
}
