import React, { useState } from "react";
import { TrendingUp } from "lucide-react";

const months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const month = (k) => months[Number(k.slice(5)) - 1];
export default function Trend({ data, metric, fmt }) {
  const [index, pick] = useState(data.length - 1);
  const values = data.map((row) => row[1]);
  const peak = Math.max(...values);
  const high = values.indexOf(peak);
  const step = Math.max(1, 10 ** (Math.floor(Math.log10(peak || 1)) - 1));
  const ceiling = Math.ceil((peak * 1.1) / (4 * step)) * 4 * step || 4;
  const floor = Math.floor((Math.min(...values) * 0.9) / (4 * step)) * 4 * step;
  const points = values.map((v, i) => [
    (1000 * i) / (values.length - 1),
    200 - (200 * (v - floor)) / (ceiling - floor),
  ]);
  const line = points.map((p) => p.join(",")).join(" ");
  const delta =
    index > 0 && values[index - 1]
      ? 100 * (values[index] / values[index - 1] - 1)
      : null;
  const total = values.reduce((sum, n) => sum + n, 0);
  const average = metric === "average order value";
  return (
    <div className="trend">
      <div className="kpis">
        <div>
          <span>{average ? "Months shown" : "Total " + metric}</span>
          <b>{average ? values.length : fmt(total)}</b>
        </div>
        <div>
          <span>Peak month · {month(data[high][0])}</span>
          <b>{fmt(peak)}</b>
        </div>
        <div>
          <span>
            {month(data[index][0])} 2025{" "}
            {delta != null && (
              <em className={delta < 0 ? "fall" : ""}>
                {delta >= 0 ? "+" : ""}
                {delta.toFixed(1)}% vs {month(data[index - 1][0])}
              </em>
            )}
          </span>
          <b>{fmt(values[index])}</b>
        </div>
      </div>
      <div className="graph">
        {[0, 1, 2, 3, 4].map((i) => (
          <small className="axis" key={i} style={{ top: i * 25 + "%" }}>
            {fmt(Math.round(ceiling - ((ceiling - floor) * i) / 4))}
          </small>
        ))}
        <svg
          viewBox="0 0 1000 200"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="shade" x1="0" y1="0" x2="0" y2="1">
              <stop stopColor="#5265df" stopOpacity=".25" />
              <stop offset="100%" stopColor="#5265df" stopOpacity=".015" />
            </linearGradient>
          </defs>
          {[0, 50, 100, 150, 200].map((y) => (
            <path
              key={y}
              d={"M0 " + y + "H1000"}
              stroke="#dfe5f1"
              strokeDasharray="4 4"
            />
          ))}
          <polygon points={"0,200 " + line + " 1000,200"} fill="url(#shade)" />
          <polyline
            points={line}
            fill="none"
            stroke="#4b59d5"
            strokeWidth="3"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {points.map(([x, y], i) => (
          <button
            type="button"
            className={index === i ? "tick selected" : "tick"}
            key={i}
            aria-label={month(data[i][0]) + " " + fmt(values[i])}
            aria-pressed={i === index}
            style={{ left: x / 10 + "%", top: y / 2 + "%" }}
            onClick={() => pick(i)}
            onFocus={() => pick(i)}
            onMouseEnter={() => pick(i)}
          />
        ))}
        {data.map(([k], i) => (
          <span
            className={index === i ? "chosen" : ""}
            key={k}
            style={{ left: points[i][0] / 10 + "%" }}
          >
            {month(k)}
          </span>
        ))}
      </div>
      <div className="caption">
        <TrendingUp size={15} />
        Select a point for its value and change from the previous result.
      </div>
    </div>
  );
}
