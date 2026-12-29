import type { Interval, Ratio } from "./types";
import { label } from "../data";
const fmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const percent = (n: number, delta = false) =>
  (delta && n > 0 ? "+" : "") + fmt.format(n * 100) + (delta ? " pp" : "%");
export function Estimate({
  metric,
  delta = false,
}: {
  metric: Ratio;
  delta?: boolean;
}) {
  return (
    <>
      {metric.value == null ? "—" : percent(metric.value, delta)}
      <small>
        {metric.numerator} / {metric.denominator}
        {metric.value == null && metric.reason
          ? " · " + label(metric.reason)
          : ""}
      </small>
    </>
  );
}
export function Range({
  interval: i,
  delta = false,
}: {
  interval: Interval;
  delta?: boolean;
}) {
  return (
    <>
      {i.low == null || i.high == null
        ? label(i.reason || "Unavailable")
        : percent(i.low, delta) + " to " + percent(i.high, delta)}
      {i.invalid > 0 && <small>{i.invalid} invalid resamples</small>}
    </>
  );
}
export function Table({
  children,
  title,
}: {
  children: React.ReactNode;
  title: string;
}) {
  return (
    <div className="data-scroll" role="region" tabIndex={0} aria-label={title}>
      <table aria-label={title}>{children}</table>
    </div>
  );
}
