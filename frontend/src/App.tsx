import { Route, Routes } from "react-router-dom";
import { useEventStream } from "./api/useEvents";
import { Layout } from "./components/Layout";
import { ComingSoonPage } from "./pages/ComingSoonPage";
import { DispatchConsolePage } from "./pages/DispatchConsolePage";
import { FleetQueuePage } from "./pages/FleetQueuePage";
import { LiveMapPage } from "./pages/LiveMapPage";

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
        <Route
          path="/rules"
          element={
            <ComingSoonPage
              title="Rules lab"
              description="Monaco EDL editor, line/column validation markers, and ANTLR vs handwritten AST comparison."
            />
          }
        />
        <Route
          path="/concurrency"
          element={
            <ComingSoonPage
              title="Concurrency lab"
              description="Safe vs unsafe executor experiments across shared-memory and message-passing models."
            />
          }
        />
      </Routes>
    </Layout>
  );
}
