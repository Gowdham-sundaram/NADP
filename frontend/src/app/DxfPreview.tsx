export type DxfEntity = {
  type: string;
  handle: string;
  layer: string;
  geometry: Record<string, unknown>;
  label: string;
  asset_id?: string | null;
  asset_tag?: string | null;
  review_status?: string;
  reviewer?: string;
};

type Point = [number, number];
type Props = { entities: DxfEntity[] };

function point(value: unknown): Point | null {
  if (!Array.isArray(value) || value.length < 2) return null;
  const x = Number(value[0]);
  const y = Number(value[1]);
  return Number.isFinite(x) && Number.isFinite(y) ? [x, y] : null;
}

function pointsFor(entity: DxfEntity): Point[] {
  const geometry = entity.geometry;
  if (entity.type === "LINE") {
    return [point(geometry.start), point(geometry.end)].filter((value): value is Point => value !== null);
  }
  if (entity.type === "POLYLINE" || entity.type === "LWPOLYLINE") {
    return Array.isArray(geometry.points)
      ? geometry.points.map(point).filter((value): value is Point => value !== null)
      : [];
  }
  return [point(geometry.insert)].filter((value): value is Point => value !== null);
}

export default function DxfPreview({ entities }: Props) {
  const allPoints = entities.flatMap(pointsFor);
  if (!allPoints.length) {
    return <div className="dxf-empty">This DXF contains no supported line, polyline, or text geometry to preview.</div>;
  }

  const minX = Math.min(...allPoints.map(([x]) => x));
  const maxX = Math.max(...allPoints.map(([x]) => x));
  const minY = Math.min(...allPoints.map(([, y]) => y));
  const maxY = Math.max(...allPoints.map(([, y]) => y));
  const width = 900;
  const height = 460;
  const padding = 28;
  const scale = Math.min(
    (width - padding * 2) / Math.max(maxX - minX, 1),
    (height - padding * 2) / Math.max(maxY - minY, 1),
  );
  const transform = ([x, y]: Point): Point => [
    padding + (x - minX) * scale,
    height - padding - (y - minY) * scale,
  ];

  return (
    <div className="dxf-preview-wrap">
      <svg className="dxf-preview" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Limited DXF line and label preview">
        <rect x="0" y="0" width={width} height={height} rx="7" fill="#f7fafc" />
        {entities.map((entity) => {
          const entityPoints = pointsFor(entity);
          if (entity.type === "LINE" && entityPoints.length === 2) {
            const [start, end] = entityPoints.map(transform);
            return <line key={entity.handle} x1={start[0]} y1={start[1]} x2={end[0]} y2={end[1]} stroke="#527c9b" strokeWidth="1.5" />;
          }
          if ((entity.type === "POLYLINE" || entity.type === "LWPOLYLINE") && entityPoints.length > 1) {
            const coordinates = entityPoints.map(transform).map(([x, y]) => `${x},${y}`).join(" ");
            return <polyline key={entity.handle} points={coordinates} fill="none" stroke="#527c9b" strokeWidth="1.5" />;
          }
          if (entity.label && entityPoints.length) {
            const [x, y] = transform(entityPoints[0]);
            return <text key={entity.handle} x={x} y={y} fill="#b35442" fontSize="11">{entity.label.slice(0, 60)}</text>;
          }
          return null;
        })}
      </svg>
      <div className="dxf-scale-note">Preview scales supported geometry to fit. This is not a certified engineering drawing.</div>
    </div>
  );
}
