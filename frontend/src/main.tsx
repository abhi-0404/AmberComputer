import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AttentionProvider } from "./context/AttentionContext";
import { ProjectProvider } from "./context/ProjectContext";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <ProjectProvider>
        <AttentionProvider>
          <App />
        </AttentionProvider>
      </ProjectProvider>
    </BrowserRouter>
  </StrictMode>,
);
