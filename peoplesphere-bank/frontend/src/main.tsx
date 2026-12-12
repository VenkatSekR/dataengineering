import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import CustomerPortal from "./CustomerPortal";
import "./styles.css";

const Application = window.location.pathname.startsWith("/admin") ? App : CustomerPortal;

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Application />
  </React.StrictMode>,
);
