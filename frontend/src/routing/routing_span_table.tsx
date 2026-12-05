import {formatFinite, visibleSpanColumns, type RoutingSolution} from "./routing_result";

export function RoutingSpanTable({spans}: {spans: RoutingSolution["spans"]}) {
  const columns = visibleSpanColumns(spans);
  if (!columns.length) return null;
  return <table><thead><tr><th>档</th>{columns.map(column => <th key={column.key}>{column.label}</th>)}</tr></thead>
    <tbody>{spans.map((span, index) => <tr key={index}><td>{index + 1}</td>
      {columns.map(column => <td key={column.key}>{formatFinite(span[column.key])}</td>)}</tr>)}</tbody></table>;
}
