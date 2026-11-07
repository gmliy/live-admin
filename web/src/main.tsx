import React from "react";
import { createRoot } from "react-dom/client";

function App() {
  return <p>Live Admin — M1 placeholder</p>;
}

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
