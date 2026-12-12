import React from "react";
import ReactDOM from "react-dom/client";
import { FactoryCanvas } from "./FactoryCanvas";

function App() {
  return (
    <div style={{ width: "100vw", height: "100vh" }}>
      <FactoryCanvas />
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
