import { MapContainer, TileLayer } from "react-leaflet";
import 'leaflet/dist/leaflet.css'
import type { ItineraryResult } from "../../types/visualization";

type MapViewProps = {
  data: ItineraryResult[]
}

export function MapView({ data }: MapViewProps) {
    return (
         <div className="map-view">
      <MapContainer
        center={[50.1109, 8.6821]}
        zoom={6}
        className="regesta-map"
      >
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        />
      </MapContainer>

      <p>Itinerary-Ergebnisse: {data.length}</p>
    </div>
    )
}