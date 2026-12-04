// Stylesheet order matters: the design system first, then the App (whose Signal 2 / view stylesheets refine it).
import "./design/tokens.css";
import "./design/base.css";
import "./design/shell.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { TauriBridge } from "./api/bridge";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App bridge={new TauriBridge()} />
  </StrictMode>,
);
