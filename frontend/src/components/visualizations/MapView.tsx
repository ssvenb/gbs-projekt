import { MapContainer, TileLayer } from "react-leaflet";
import 'leaflet/dist/leaflet.css'


export function MapView() {
    return (
        <MapContainer
            center={[50.1109, 8.6821]}
            zoom={6}
            className="regesta-map"
        >        
            <TileLayer
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            />
        </MapContainer>
    )
}