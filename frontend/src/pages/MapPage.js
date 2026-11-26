import { useState, useEffect } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { LogisticsMap, statusColors } from '@/components/map/LogisticsMap';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { 
    Search,
    Truck, 
    Warehouse, 
    Bike, 
    Package,
    Filter,
    MapPin,
    RefreshCw,
    Shield,
    Thermometer
} from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const assetTypeConfig = {
    all: { label: 'All Assets', icon: Package, color: 'bg-slate-100 text-slate-700' },
    truck: { label: 'Trucks', icon: Truck, color: 'bg-emerald-100 text-emerald-700' },
    minivan: { label: 'Minivans', icon: Truck, color: 'bg-green-100 text-green-700' },
    tanker: { label: 'Tankers', icon: Truck, color: 'bg-orange-100 text-orange-700' },
    reefer_truck: { label: 'Reefer Trucks', icon: Thermometer, color: 'bg-sky-100 text-sky-700' },
    bike: { label: 'Motorbikes', icon: Bike, color: 'bg-amber-100 text-amber-700' },
    tricycle: { label: 'Tricycles', icon: Bike, color: 'bg-yellow-100 text-yellow-700' },
    bicycle: { label: 'Bicycles', icon: Bike, color: 'bg-lime-100 text-lime-700' },
    drone: { label: 'Drones', icon: Package, color: 'bg-pink-100 text-pink-700' },
    warehouse: { label: 'Warehouses', icon: Warehouse, color: 'bg-blue-100 text-blue-700' },
    cold_storage: { label: 'Cold Storage', icon: Thermometer, color: 'bg-cyan-100 text-cyan-700' },
    dark_store: { label: 'Dark Stores', icon: Package, color: 'bg-purple-100 text-purple-700' },
};

const statusConfig = {
    all: { label: 'All Status', color: 'bg-slate-100 text-slate-700' },
    available: { label: 'Available', color: 'bg-green-100 text-green-700' },
    busy: { label: 'Busy', color: 'bg-amber-100 text-amber-700' },
    maintenance: { label: 'Maintenance', color: 'bg-red-100 text-red-700' },
    offline: { label: 'Offline', color: 'bg-slate-100 text-slate-700' },
};

const formatNaira = (amount) => {
    return new Intl.NumberFormat('en-NG', {
        style: 'currency',
        currency: 'NGN',
        minimumFractionDigits: 0
    }).format(amount);
};

export default function MapPage() {
    const [assets, setAssets] = useState([]);
    const [loading, setLoading] = useState(true);
    const [selectedAsset, setSelectedAsset] = useState(null);
    const [filters, setFilters] = useState({
        type: 'all',
        status: 'all',
        city: '',
        trustedOnly: false
    });

    useEffect(() => {
        fetchAssets();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [filters.type, filters.status, filters.trustedOnly]);

    const fetchAssets = async () => {
        try {
            const params = new URLSearchParams();
            if (filters.type !== 'all') params.append('asset_type', filters.type);
            if (filters.status !== 'all') params.append('status', filters.status);
            if (filters.trustedOnly) params.append('trusted_only', 'true');
            if (filters.city) params.append('city', filters.city);

            const response = await axios.get(`${API}/assets?${params}`);
            setAssets(response.data);
        } catch (error) {
            console.error('Error fetching assets:', error);
            toast.error('Failed to load assets');
        } finally {
            setLoading(false);
        }
    };

    const handleAssetClick = (asset) => {
        setSelectedAsset(asset);
    };

    const filteredAssets = assets.filter(asset => {
        if (filters.city && !asset.location.city.toLowerCase().includes(filters.city.toLowerCase())) {
            return false;
        }
        return true;
    });

    // Count assets by type
    const assetCounts = {
        all: assets.length,
        truck: assets.filter(a => a.asset_type === 'truck').length,
        minivan: assets.filter(a => a.asset_type === 'minivan').length,
        tanker: assets.filter(a => a.asset_type === 'tanker').length,
        reefer_truck: assets.filter(a => a.asset_type === 'reefer_truck').length,
        bike: assets.filter(a => a.asset_type === 'bike').length,
        tricycle: assets.filter(a => a.asset_type === 'tricycle').length,
        bicycle: assets.filter(a => a.asset_type === 'bicycle').length,
        drone: assets.filter(a => a.asset_type === 'drone').length,
        warehouse: assets.filter(a => a.asset_type === 'warehouse').length,
        cold_storage: assets.filter(a => a.asset_type === 'cold_storage').length,
        dark_store: assets.filter(a => a.asset_type === 'dark_store').length,
    };

    // Count by status
    const statusCounts = {
        all: assets.length,
        available: assets.filter(a => a.status === 'available').length,
        busy: assets.filter(a => a.status === 'busy').length,
        maintenance: assets.filter(a => a.status === 'maintenance').length,
        offline: assets.filter(a => a.status === 'offline').length,
    };

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="map-title">
                            Asset Map
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            View all available assets across Nigeria
                        </p>
                    </div>
                    <Button 
                        variant="outline" 
                        onClick={fetchAssets}
                        className="rounded-sm"
                        data-testid="refresh-map-btn"
                    >
                        <RefreshCw className="w-4 h-4 mr-2" />
                        Refresh
                    </Button>
                </div>

                {/* Filters */}
                <Card className="rounded-sm">
                    <CardContent className="p-4">
                        <div className="flex flex-col lg:flex-row gap-4">
                            {/* Search by city */}
                            <div className="relative flex-1 max-w-xs">
                                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                                <Input
                                    placeholder="Search by city..."
                                    value={filters.city}
                                    onChange={(e) => setFilters({ ...filters, city: e.target.value })}
                                    className="pl-10 rounded-sm"
                                    data-testid="map-city-search"
                                />
                            </div>

                            {/* Asset Type Filter */}
                            <div className="flex flex-wrap gap-2">
                                {Object.entries(assetTypeConfig).slice(0, 8).map(([key, config]) => (
                                    <Button
                                        key={key}
                                        variant={filters.type === key ? 'default' : 'outline'}
                                        size="sm"
                                        onClick={() => setFilters({ ...filters, type: key })}
                                        className="rounded-sm"
                                        data-testid={`filter-type-${key}`}
                                    >
                                        <config.icon className="w-4 h-4 mr-1" />
                                        {config.label}
                                        <Badge variant="secondary" className="ml-1.5 text-xs">
                                            {assetCounts[key]}
                                        </Badge>
                                    </Button>
                                ))}
                            </div>

                            {/* Trusted Only Toggle */}
                            <Button
                                variant={filters.trustedOnly ? 'default' : 'outline'}
                                size="sm"
                                onClick={() => setFilters({ ...filters, trustedOnly: !filters.trustedOnly })}
                                className="rounded-sm"
                                data-testid="filter-trusted"
                            >
                                <Shield className="w-4 h-4 mr-1" />
                                Trusted Only
                            </Button>
                        </div>

                        {/* Status Filter */}
                        <div className="flex flex-wrap gap-2 mt-3 pt-3 border-t">
                            <span className="text-sm text-muted-foreground flex items-center mr-2">
                                <Filter className="w-4 h-4 mr-1" /> Status:
                            </span>
                            {Object.entries(statusConfig).map(([key, config]) => (
                                <Button
                                    key={key}
                                    variant="ghost"
                                    size="sm"
                                    onClick={() => setFilters({ ...filters, status: key })}
                                    className={`rounded-full h-7 ${filters.status === key ? config.color : ''}`}
                                    data-testid={`filter-status-${key}`}
                                >
                                    {key !== 'all' && (
                                        <span 
                                            className="w-2 h-2 rounded-full mr-1.5"
                                            style={{ backgroundColor: statusColors[key] }}
                                        />
                                    )}
                                    {config.label}
                                    <span className="ml-1 text-xs opacity-70">({statusCounts[key]})</span>
                                </Button>
                            ))}
                        </div>
                    </CardContent>
                </Card>

                {/* Map and Details */}
                <div className="grid lg:grid-cols-3 gap-6">
                    {/* Map */}
                    <div className="lg:col-span-2">
                        <Card className="rounded-sm overflow-hidden">
                            <CardContent className="p-0">
                                {loading ? (
                                    <div className="h-[500px] bg-muted animate-pulse flex items-center justify-center">
                                        <span className="text-muted-foreground">Loading map...</span>
                                    </div>
                                ) : (
                                    <LogisticsMap
                                        assets={filteredAssets}
                                        height="500px"
                                        onAssetClick={handleAssetClick}
                                        fitBounds={filteredAssets.length > 0}
                                    />
                                )}
                            </CardContent>
                        </Card>
                    </div>

                    {/* Asset Details / List */}
                    <div className="space-y-4">
                        {selectedAsset ? (
                            <Card className="rounded-sm">
                                <CardHeader className="pb-3">
                                    <div className="flex items-start justify-between">
                                        <CardTitle className="text-lg">{selectedAsset.name}</CardTitle>
                                        <Button 
                                            variant="ghost" 
                                            size="sm"
                                            onClick={() => setSelectedAsset(null)}
                                        >
                                            ✕
                                        </Button>
                                    </div>
                                </CardHeader>
                                <CardContent className="space-y-4">
                                    <div className="flex items-center gap-2">
                                        <Badge className={assetTypeConfig[selectedAsset.asset_type]?.color}>
                                            {assetTypeConfig[selectedAsset.asset_type]?.label}
                                        </Badge>
                                        <Badge 
                                            variant="outline"
                                            style={{ 
                                                borderColor: statusColors[selectedAsset.status],
                                                color: statusColors[selectedAsset.status]
                                            }}
                                        >
                                            {selectedAsset.status}
                                        </Badge>
                                        {selectedAsset.is_trusted && (
                                            <Badge className="badge-gold">
                                                <Shield className="w-3 h-3 mr-1" />
                                                Trusted
                                            </Badge>
                                        )}
                                    </div>

                                    <div className="space-y-2 text-sm">
                                        <div className="flex items-center gap-2">
                                            <MapPin className="w-4 h-4 text-muted-foreground" />
                                            <span>{selectedAsset.location.address || selectedAsset.location.city}, {selectedAsset.location.state}</span>
                                        </div>
                                        <div className="flex justify-between py-2 border-t">
                                            <span className="text-muted-foreground">Capacity</span>
                                            <span className="font-medium">{selectedAsset.capacity.available_weight} / {selectedAsset.capacity.total_weight} kg</span>
                                        </div>
                                        {selectedAsset.price_per_km && (
                                            <div className="flex justify-between py-2 border-t">
                                                <span className="text-muted-foreground">Rate</span>
                                                <span className="font-medium text-emerald-600">{formatNaira(selectedAsset.price_per_km)}/km</span>
                                            </div>
                                        )}
                                        {selectedAsset.price_per_day && (
                                            <div className="flex justify-between py-2 border-t">
                                                <span className="text-muted-foreground">Rate</span>
                                                <span className="font-medium text-blue-600">{formatNaira(selectedAsset.price_per_day)}/day</span>
                                            </div>
                                        )}
                                        {selectedAsset.temperature && (
                                            <div className="flex justify-between py-2 border-t">
                                                <span className="text-muted-foreground">Temperature</span>
                                                <span className="font-medium">{selectedAsset.temperature}°C</span>
                                            </div>
                                        )}
                                    </div>

                                    <Button className="w-full rounded-sm" data-testid="book-asset-btn">
                                        Book This Asset
                                    </Button>
                                </CardContent>
                            </Card>
                        ) : (
                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="text-lg">
                                        Assets ({filteredAssets.length})
                                    </CardTitle>
                                </CardHeader>
                                <CardContent className="max-h-[400px] overflow-y-auto space-y-2">
                                    {filteredAssets.length === 0 ? (
                                        <div className="text-center py-8 text-muted-foreground">
                                            <Package className="w-12 h-12 mx-auto mb-2 opacity-50" />
                                            <p>No assets found</p>
                                            <p className="text-sm">Try adjusting your filters</p>
                                        </div>
                                    ) : (
                                        filteredAssets.map((asset) => {
                                            const TypeIcon = assetTypeConfig[asset.asset_type]?.icon || Package;
                                            return (
                                                <div
                                                    key={asset.id}
                                                    onClick={() => setSelectedAsset(asset)}
                                                    className="p-3 border rounded-sm cursor-pointer hover:bg-accent transition-colors"
                                                    data-testid="asset-list-item"
                                                >
                                                    <div className="flex items-center gap-3">
                                                        <div className={`w-8 h-8 rounded-sm flex items-center justify-center ${assetTypeConfig[asset.asset_type]?.color}`}>
                                                            <TypeIcon className="w-4 h-4" />
                                                        </div>
                                                        <div className="flex-1 min-w-0">
                                                            <div className="font-medium truncate">{asset.name}</div>
                                                            <div className="text-xs text-muted-foreground">
                                                                {asset.location.city}
                                                            </div>
                                                        </div>
                                                        <span 
                                                            className="w-2 h-2 rounded-full"
                                                            style={{ backgroundColor: statusColors[asset.status] }}
                                                        />
                                                    </div>
                                                </div>
                                            );
                                        })
                                    )}
                                </CardContent>
                            </Card>
                        )}

                        {/* Legend */}
                        <Card className="rounded-sm">
                            <CardHeader className="pb-2">
                                <CardTitle className="text-sm font-medium">Legend</CardTitle>
                            </CardHeader>
                            <CardContent>
                                <div className="grid grid-cols-2 gap-2 text-xs">
                                    <div className="flex items-center gap-2">
                                        <span className="w-3 h-3 rounded-full" style={{ backgroundColor: statusColors.available }} />
                                        <span>Available</span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <span className="w-3 h-3 rounded-full" style={{ backgroundColor: statusColors.busy }} />
                                        <span>Busy</span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <span className="w-3 h-3 rounded-full" style={{ backgroundColor: statusColors.in_transit }} />
                                        <span>In Transit</span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <span className="w-3 h-3 rounded-full" style={{ backgroundColor: statusColors.maintenance }} />
                                        <span>Maintenance</span>
                                    </div>
                                </div>
                            </CardContent>
                        </Card>
                    </div>
                </div>
            </div>
        </DashboardLayout>
    );
}
