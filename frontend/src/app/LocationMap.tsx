import { MapContainer, Marker, Popup, TileLayer, useMapEvents } from "react-leaflet";
import L from "leaflet";
import type { SiteLocation } from "./siteLocation";

export type CoordinateRecord = {
  id?: string;
  asset_tag: string;
  latitude: number | null;
  longitude: number | null;
  coordinate_system?: string;
  source_package?: string;
  source_row?: string;
  status: string;
  qa_note: string;
};

export type CoordinateResponse = {
  coordinate_system: string;
  records: CoordinateRecord[];
};

type Props = {
  records: CoordinateRecord[];
  height?: number;
  onPick?: (latitude: number, longitude: number) => void;
  onSelect?: (assetTag: string) => void;
  siteLocation?: SiteLocation;
};

function MapPicker({ onPick }: { onPick?: Props["onPick"] }) {
  useMapEvents({
    click(event) {
      onPick?.(event.latlng.lat, event.latlng.lng);
    },
  });
  return null;
}

export default function LocationMap({ records, height = 245, onPick, onSelect, siteLocation }: Props) {
  const tagCounts = new Map<string, number>();
  for (const record of records) tagCounts.set(record.asset_tag, (tagCounts.get(record.asset_tag) ?? 0) + 1);
  const mappedRecords = records.filter(
    (record): record is CoordinateRecord & { latitude: number; longitude: number } =>
      record.latitude !== null && record.longitude !== null &&
      record.latitude >= -90 && record.latitude <= 90 &&
      record.longitude >= -180 && record.longitude <= 180 &&
      tagCounts.get(record.asset_tag) === 1,
  );
  const center: [number, number] = siteLocation
    ? [siteLocation.latitude, siteLocation.longitude]
    : mappedRecords.length
    ? [
      mappedRecords.reduce((sum, record) => sum + record.latitude, 0) / mappedRecords.length,
      mappedRecords.reduce((sum, record) => sum + record.longitude, 0) / mappedRecords.length,
    ]
    : [-10, -25];
  const span = mappedRecords.length && !siteLocation
    ? Math.max(
      Math.max(...mappedRecords.map((record) => record.latitude)) - Math.min(...mappedRecords.map((record) => record.latitude)),
      Math.max(...mappedRecords.map((record) => record.longitude)) - Math.min(...mappedRecords.map((record) => record.longitude)),
    )
    : 2;
  const zoom = siteLocation ? 6 : Math.max(3, Math.min(16, Math.round(12 - Math.log2(Math.max(span, 0.00001) / 0.01))));

  return (
    <MapContainer center={center} zoom={zoom} scrollWheelZoom={false} style={{ height, width: "100%" }} className="synthetic-map">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <MapPicker onPick={onPick} />
      {siteLocation && (
        <Marker
          position={[siteLocation.latitude, siteLocation.longitude]}
          icon={L.divIcon({ className: "facility-marker", html: "<span></span>" })}
        >
          <Popup><strong>{siteLocation.label}</strong><br />{siteLocation.note}<br />Illustrative location only; not a verified facility coordinate.</Popup>
        </Marker>
      )}
      {mappedRecords.map((record) => (
        <Marker
          key={record.asset_tag}
          position={[record.latitude, record.longitude]}
          icon={L.divIcon({ className: "synthetic-marker", html: "<span></span>" })}
          eventHandlers={{ click: () => onSelect?.(record.asset_tag) }}
        >
          <Popup><strong>{record.asset_tag}</strong><br />{record.qa_note}</Popup>
        </Marker>
      ))}
    </MapContainer>
  );
}
