import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/index.css";
import "./style.css";

// Avoid loading the investigator bundle (including fixture titles) on a blind visit.
const Runs = lazy(() => import("./main"));
const Review = lazy(() => import("./review/Review"));
const reviewing = () => location.hash.startsWith("#review");
function Shell() {
  const [blind, setBlind] = useState(reviewing);
  useEffect(() => {
    const navigate = () => setBlind(reviewing());
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    document.title = blind
      ? "Verdikt · Blind review"
      : "Verdikt · Run investigation";
    window.scrollTo(0, 0);
  }, [blind]);
  return (
    <Suspense
      fallback={
        <p role="status" className="empty">
          Opening workspace…
        </p>
      }
    >
      {blind ? <Review /> : <Runs />}
    </Suspense>
  );
}
createRoot(document.getElementById("root")!).render(<Shell />);
