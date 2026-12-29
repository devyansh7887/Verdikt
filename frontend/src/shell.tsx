import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/index.css";
import "./style.css";

// Avoid loading the investigator bundle (including fixture titles) on a blind visit.
const Runs = lazy(() => import("./main"));
const Review = lazy(() => import("./review/Review"));
const Reports = lazy(() => import("./report/Reports"));
const section = () => location.hash.split("?")[0];
function Shell() {
  const [route, setRoute] = useState(section);
  useEffect(() => {
    const navigate = () => setRoute(section());
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    document.title =
      route === "#reports"
        ? "Verdikt · Reports"
        : route === "#review"
          ? "Verdikt · Blind review"
          : "Verdikt · Run investigation";
    window.scrollTo(0, 0);
  }, [route]);
  return (
    <Suspense
      fallback={
        <p role="status" className="empty">
          Opening workspace…
        </p>
      }
    >
      {route === "#review" ? (
        <Review />
      ) : route === "#reports" ? (
        <Reports />
      ) : (
        <Runs />
      )}
    </Suspense>
  );
}
createRoot(document.getElementById("root")!).render(<Shell />);
