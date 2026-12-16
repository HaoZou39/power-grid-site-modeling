import {formatFinite, visibleSpanColumns, type RoutingSolution} from "./routing_result";

export function RoutingSpanTable({spans}: {spans: RoutingSolution["spans"]}) {
  const columns = visibleSpanColumns(spans);
  const hasClearance = spans.some(span => span.highrise_clearance);
  if (!columns.length && !hasClearance) return null;
  return <table><thead><tr><th>档</th>{columns.map(column => <th key={column.key}>{column.label}</th>)}{hasClearance && <th>至最近楼群 / 要求（m）</th>}</tr></thead>
    <tbody>{spans.map((span, index) => <tr key={index}><td>{index + 1}</td>
      {columns.map(column => <td key={column.key}>{formatFinite(span[column.key])}</td>)}{hasClearance && <td>{span.highrise_clearance?.gap_m != null ? `${formatFinite(span.highrise_clearance.gap_m, 2)} / ${span.highrise_clearance.limit_m}` : "无已确认楼群"}</td>}</tr>)}</tbody></table>;
}
