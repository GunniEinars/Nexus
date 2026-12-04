import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { TauriBridge } from "./api/bridge";
import "./design/tokens.css";
import "./design/base.css";
import "./design/shell.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App bridge={new TauriBridge()} />
  </StrictMode>,
);
