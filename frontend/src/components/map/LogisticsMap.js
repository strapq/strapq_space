import { useEffect } from 'react';
import L from 'leaflet';
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';

// Fix for default marker icons in react-leaflet
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
    iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png',
    iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
    shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
});

// Custom marker icons
const createCustomIcon = (color) => {
    return L.divIcon({
        className: 'custom-marker',
        html: `<div style="
            background-color: ${color};
            width: 32px;
            height: 32px;
            border-radius: 50%;
            border: 3px solid white;
            box-shadow: 0 2px 8px rgba(0,0,0,0.3);
            display: flex;
            align-items: center;
            justify-content: center;
        "></div>`,
        iconSize: [32, 32],
        iconAnchor: [16, 32],
        popupAnchor: [0, -32],
    });
};

export const assetIcons = {
    warehouse: createCustomIcon('#3B82F6'),      // Blue
    cold_storage: createCustomIcon('#06B6D4'),   // Cyan
    dark_store: createCustomIcon('#8B5CF6'),     // Purple
    truck: createCustomIcon('#059669'),          // Green
    minivan: createCustomIcon('#10B981'),        // Light green
    tanker: createCustomIcon('#EA580C'),         // Orange
    reefer_truck: createCustomIcon('#0284C7'),   // Sky blue
    bike: createCustomIcon('#F59E0B'),           // Amber
    tricycle: createCustomIcon('#EAB308'),       // Yellow (keke)
    bicycle: createCustomIcon('#84CC16'),        // Lime
    drone: createCustomIcon('#EC4899'),          // Pink
    default: createCustomIcon('#64748B'),        // Gray
};

export const statusColors = {
    available: '#22C55E',
    busy: '#F59E0B',
    in_transit: '#3B82F6',
    maintenance: '#EF4444',
    offline: '#94A3B8',
};

// Component to fit bounds
const FitBounds = ({ assets }) => {
    const map = useMap();
    
    useEffect(() => {
        if (assets && assets.length > 0) {
            const bounds = L.latLngBounds(
                assets.map(a => [a.location.lat, a.location.lng])
            );
            map.fitBounds(bounds, { padding: [50, 50], maxZoom: 12 });
        }
    }, [assets, map]);
    
    return null;
};

export const LogisticsMap = ({ 
    assets = [], 
    center = [9.0820, 8.6753], // Nigeria center
    zoom = 6,
    height = '400px',
    onAssetClick,
    showPopups = true,
    fitBounds = false
}) => {
    const formatNaira = (amount) => {
        return new Intl.NumberFormat('en-NG', {
            style: 'currency',
            currency: 'NGN',
            minimumFractionDigits: 0
        }).format(amount);
    };

    const getAssetTypeLabel = (type) => {
        const labels = {
            warehouse: 'Warehouse',
            cold_storage: 'Cold Storage',
            dark_store: 'Dark Store',
            truck: 'Truck',
            minivan: 'Minivan',
            tanker: 'Tanker',
            reefer_truck: 'Reefer Truck',
            bike: 'Motorbike',
            tricycle: 'Tricycle',
            bicycle: 'Bicycle',
            drone: 'Drone'
        };
        return labels[type] || type;
    };

    return (
        <MapContainer
            center={center}
            zoom={zoom}
            style={{ height, width: '100%', borderRadius: '4px' }}
            className="map-container"
        >
            <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            
            {fitBounds && assets.length > 0 && <FitBounds assets={assets} />}
            
            {assets.map((asset) => (
                <Marker
                    key={asset.id}
                    position={[asset.location.lat, asset.location.lng]}
                    icon={assetIcons[asset.asset_type] || assetIcons.default}
                    eventHandlers={{
                        click: () => onAssetClick && onAssetClick(asset)
                    }}
                >
                    {showPopups && (
                        <Popup>
                            <div className="min-w-[200px]">
                                <div className="font-semibold text-base mb-1">{asset.name}</div>
                                <div className="text-sm text-gray-600 mb-2">
                                    {getAssetTypeLabel(asset.asset_type)}
                                    {asset.wheeler_type && ` (${asset.wheeler_type}W)`}
                                </div>
                                <div className="flex items-center gap-2 mb-2">
                                    <span 
                                        className="w-2 h-2 rounded-full"
                                        style={{ backgroundColor: statusColors[asset.status] || statusColors.offline }}
                                    />
                                    <span className="text-sm capitalize">{asset.status}</span>
                                    {asset.is_trusted && (
                                        <span className="text-xs bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded">
                                            Trusted
                                        </span>
                                    )}
                                </div>
                                <div className="text-sm text-gray-600 mb-1">
                                    📍 {asset.location.city}, {asset.location.state}
                                </div>
                                <div className="text-sm text-gray-600 mb-1">
                                    📦 Capacity: {asset.capacity.available_weight} kg available
                                </div>
                                {asset.price_per_km && (
                                    <div className="text-sm font-medium text-emerald-600">
                                        {formatNaira(asset.price_per_km)}/km
                                    </div>
                                )}
                                {asset.price_per_day && (
                                    <div className="text-sm font-medium text-blue-600">
                                        {formatNaira(asset.price_per_day)}/day
                                    </div>
                                )}
                            </div>
                        </Popup>
                    )}
                </Marker>
            ))}
        </MapContainer>
    );
};

export default LogisticsMap;
