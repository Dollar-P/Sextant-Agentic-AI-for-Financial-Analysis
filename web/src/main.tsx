import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { WorkspaceProvider } from "./lib/workspace";
import Shell from "./ui/Shell";
import Evaluation from "./features/lab/Evaluation";
import Asset from "./features/market/Asset";
import AnalysisLive from "./features/analysis/AnalysisLive";
import { ExperimentDetail, ExperimentList } from "./features/lab/Experiments";
import { PromptList, PromptView } from "./features/plugins/Prompts";
import Run from "./features/reports/Run";
import Runs from "./features/lab/Runs";
import Snapshot from "./features/reports/Snapshot";
import Tools from "./features/plugins/Tools";
import { Analysis } from "./features/analysis/Analysis";
import { Explore } from "./features/market/Explore";
import { Reports } from "./features/reports/Reports";
import { Home } from "./features/workspace/Home";
import { Settings } from "./features/workspace/Settings";
import { Watchlist } from "./features/workspace/Watchlist";
import "./styles/base.css";
import "./styles/research.css";
import "./features/market/asset.css";
import "./features/analysis/analysis.css";
import "./features/lab/lab.css";
import "./features/workspace/product.css";
import "./features/workspace/home.css";
import "./ui/shell.css";

function App() {
  return (
    <Routes>
        <Route element={<Shell />}>
          <Route index element={<Home />} />
          <Route path="/explore" element={<Explore />} />
          <Route path="/analysis" element={<Analysis />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/watchlist" element={<Watchlist />} />
          <Route path="/asset/:ticker" element={<Asset />} />
          <Route path="/analysis/:id" element={<AnalysisLive />} />
          <Route path="/runs" element={<Runs />} />
          <Route path="/run/:id" element={<Run />} />
          <Route path="/snapshot/:id" element={<Snapshot />} />
          <Route path="/evaluation" element={<Evaluation />} />
          <Route path="/prompts" element={<PromptList />} />
          <Route path="/prompts/:kind/:name/:version" element={<PromptView />} />
          <Route path="/experiments" element={<ExperimentList />} />
          <Route path="/experiments/:id" element={<ExperimentDetail />} />
          <Route path="/tools" element={<Tools />} />
          <Route path="*" element={<><h1>Page unavailable</h1><Link to="/">Return home</Link></>} />
        </Route>
    </Routes>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <WorkspaceProvider><App /></WorkspaceProvider>
    </BrowserRouter>
  </StrictMode>,
);
