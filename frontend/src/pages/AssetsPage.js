import { useState, useEffect } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { 
    Plus, 
    Truck, 
    Warehouse, 
    Bike, 
    Package,
    MoreVertical,
    MapPin,
    Thermometer,
    Shield,
    Loader2,
    Trash2
} from 'lucide-react';
import { toast } from 'sonner';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const assetTypeIcons = {
    warehouse: Warehouse,
    cold_storage: Thermometer,
    dark_store: Package,
    truck: Truck,
    minivan: Truck,
    bike: Bike,
    drone: Package,
    tanker: Truck,
    bicycle: Bike,
    reefer_truck: Thermometer
};

const assetTypeLabels = {
    warehouse: 'Warehouse',
    cold_storage: 'Cold Storage',
    dark_store: 'Dark Store',
    truck: 'Truck',
    minivan: 'Minivan',
    bike: 'Motorbike',
    drone: 'Drone',
    tanker: 'Tanker',
    bicycle: 'Bicycle',
    reefer_truck: 'Reefer Truck'
};

const formatNaira = (amount) => {
    return new Intl.NumberFormat('en-NG', {
        style: 'currency',
        currency: 'NGN',
        minimumFractionDigits: 0
    }).format(amount);
};

export default function AssetsPage() {
    const { user } = useAuth();
    const [assets, setAssets] = useState([]);
    const [loading, setLoading] = useState(true);
    const [dialogOpen, setDialogOpen] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [formData, setFormData] = useState({
        name: '',
        asset_type: '',
        location: {
            address: '',
            city: '',
            state: '',
            lat: 9.0820,
            lng: 8.6753
        },
        capacity: {
            total_volume: 100,
            available_volume: 100,
            total_weight: 1000,
            available_weight: 1000
        },
        description: '',
        price_per_km: '',
        price_per_day: '',
        features: [],
        wheeler_type: '',
        temperature: ''
    });

    useEffect(() => {
        fetchAssets();
    }, []);

    const fetchAssets = async () => {
        try {
            const response = await axios.get(`${API}/assets/my`);
            setAssets(response.data);
        } catch (error) {
            console.error('Error fetching assets:', error);
            toast.error('Failed to load assets');
        } finally {
            setLoading(false);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!formData.name || !formData.asset_type || !formData.location.city) {
            toast.error('Please fill in all required fields');
            return;
        }

        setSubmitting(true);
        try {
            const payload = {
                ...formData,
                price_per_km: formData.price_per_km ? parseFloat(formData.price_per_km) : null,
                price_per_day: formData.price_per_day ? parseFloat(formData.price_per_day) : null,
                temperature: formData.temperature ? parseFloat(formData.temperature) : null,
                wheeler_type: formData.wheeler_type ? parseInt(formData.wheeler_type) : null
            };

            await axios.post(`${API}/assets`, payload);
            toast.success('Asset added successfully!');
            setDialogOpen(false);
            fetchAssets();
            resetForm();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to add asset');
        } finally {
            setSubmitting(false);
        }
    };

    const handleDelete = async (assetId) => {
        if (!window.confirm('Are you sure you want to delete this asset?')) return;

        try {
            await axios.delete(`${API}/assets/${assetId}`);
            toast.success('Asset deleted');
            fetchAssets();
        } catch (error) {
            toast.error('Failed to delete asset');
        }
    };

    const handleStatusChange = async (assetId, status) => {
        try {
            await axios.put(`${API}/assets/${assetId}/status?status=${status}`);
            toast.success('Status updated');
            fetchAssets();
        } catch (error) {
            toast.error('Failed to update status');
        }
    };

    const resetForm = () => {
        setFormData({
            name: '',
            asset_type: '',
            location: { address: '', city: '', state: '', lat: 9.0820, lng: 8.6753 },
            capacity: { total_volume: 100, available_volume: 100, total_weight: 1000, available_weight: 1000 },
            description: '',
            price_per_km: '',
            price_per_day: '',
            features: [],
            wheeler_type: '',
            temperature: ''
        });
    };

    const isVehicle = ['truck', 'minivan', 'bike', 'drone'].includes(formData.asset_type);
    const isStorage = ['warehouse', 'cold_storage', 'dark_store'].includes(formData.asset_type);

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="assets-title">My Assets</h1>
                        <p className="text-muted-foreground mt-1">
                            Manage your logistics assets and capacity
                        </p>
                    </div>
                    <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
                        <DialogTrigger asChild>
                            <Button className="rounded-sm bg-emerald-600 hover:bg-emerald-700" data-testid="add-asset-dialog-btn">
                                <Plus className="w-4 h-4 mr-2" />
                                Add Asset
                            </Button>
                        </DialogTrigger>
                        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
                            <DialogHeader>
                                <DialogTitle className="font-heading">Add New Asset</DialogTitle>
                            </DialogHeader>
                            <form onSubmit={handleSubmit} className="space-y-4 mt-4">
                                <div className="space-y-2">
                                    <Label>Asset Name *</Label>
                                    <Input
                                        placeholder="e.g., Truck #001 or Main Warehouse"
                                        value={formData.name}
                                        onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                                        className="rounded-sm"
                                        data-testid="asset-name-input"
                                    />
                                </div>

                                <div className="space-y-2">
                                    <Label>Asset Type *</Label>
                                    <Select
                                        value={formData.asset_type}
                                        onValueChange={(value) => setFormData({ ...formData, asset_type: value })}
                                    >
                                        <SelectTrigger className="rounded-sm" data-testid="asset-type-select">
                                            <SelectValue placeholder="Select type" />
                                        </SelectTrigger>
                                        <SelectContent>
                                            <SelectItem value="truck">Truck</SelectItem>
                                            <SelectItem value="minivan">Minivan</SelectItem>
                                            <SelectItem value="tanker">Tanker</SelectItem>
                                            <SelectItem value="reefer_truck">Reefer Truck (Refrigerated)</SelectItem>
                                            <SelectItem value="bike">Motorbike</SelectItem>
                                            <SelectItem value="bicycle">Bicycle</SelectItem>
                                            <SelectItem value="drone">Drone</SelectItem>
                                            <SelectItem value="warehouse">Warehouse</SelectItem>
                                            <SelectItem value="cold_storage">Cold Storage</SelectItem>
                                            <SelectItem value="dark_store">Dark Store</SelectItem>
                                        </SelectContent>
                                    </Select>
                                </div>

                                {isVehicle && (
                                    <>
                                        <div className="space-y-2">
                                            <Label>Wheeler Type</Label>
                                            <Select
                                                value={formData.wheeler_type}
                                                onValueChange={(value) => setFormData({ ...formData, wheeler_type: value })}
                                            >
                                                <SelectTrigger className="rounded-sm">
                                                    <SelectValue placeholder="Select wheeler type" />
                                                </SelectTrigger>
                                                <SelectContent>
                                                    <SelectItem value="2">2 Wheeler</SelectItem>
                                                    <SelectItem value="3">3 Wheeler</SelectItem>
                                                    <SelectItem value="4">4 Wheeler</SelectItem>
                                                    <SelectItem value="6">6 Wheeler</SelectItem>
                                                    <SelectItem value="10">10 Wheeler</SelectItem>
                                                    <SelectItem value="18">18 Wheeler</SelectItem>
                                                </SelectContent>
                                            </Select>
                                        </div>
                                        <div className="space-y-2">
                                            <Label>Price per KM (₦)</Label>
                                            <Input
                                                type="number"
                                                placeholder="100"
                                                value={formData.price_per_km}
                                                onChange={(e) => setFormData({ ...formData, price_per_km: e.target.value })}
                                                className="rounded-sm"
                                            />
                                        </div>
                                    </>
                                )}

                                {isStorage && (
                                    <>
                                        <div className="space-y-2">
                                            <Label>Price per Day (₦)</Label>
                                            <Input
                                                type="number"
                                                placeholder="5000"
                                                value={formData.price_per_day}
                                                onChange={(e) => setFormData({ ...formData, price_per_day: e.target.value })}
                                                className="rounded-sm"
                                            />
                                        </div>
                                        {formData.asset_type === 'cold_storage' && (
                                            <div className="space-y-2">
                                                <Label>Temperature (°C)</Label>
                                                <Input
                                                    type="number"
                                                    placeholder="-18"
                                                    value={formData.temperature}
                                                    onChange={(e) => setFormData({ ...formData, temperature: e.target.value })}
                                                    className="rounded-sm"
                                                />
                                            </div>
                                        )}
                                    </>
                                )}

                                <div className="grid grid-cols-2 gap-4">
                                    <div className="space-y-2">
                                        <Label>City *</Label>
                                        <Input
                                            placeholder="Lagos"
                                            value={formData.location.city}
                                            onChange={(e) => setFormData({ 
                                                ...formData, 
                                                location: { ...formData.location, city: e.target.value }
                                            })}
                                            className="rounded-sm"
                                            data-testid="asset-city-input"
                                        />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>State</Label>
                                        <Input
                                            placeholder="Lagos"
                                            value={formData.location.state}
                                            onChange={(e) => setFormData({ 
                                                ...formData, 
                                                location: { ...formData.location, state: e.target.value }
                                            })}
                                            className="rounded-sm"
                                        />
                                    </div>
                                </div>

                                <div className="space-y-2">
                                    <Label>Address</Label>
                                    <Input
                                        placeholder="123 Main Street"
                                        value={formData.location.address}
                                        onChange={(e) => setFormData({ 
                                            ...formData, 
                                            location: { ...formData.location, address: e.target.value }
                                        })}
                                        className="rounded-sm"
                                    />
                                </div>

                                <div className="grid grid-cols-2 gap-4">
                                    <div className="space-y-2">
                                        <Label>Capacity (kg)</Label>
                                        <Input
                                            type="number"
                                            placeholder="1000"
                                            value={formData.capacity.total_weight}
                                            onChange={(e) => setFormData({ 
                                                ...formData, 
                                                capacity: { 
                                                    ...formData.capacity, 
                                                    total_weight: parseInt(e.target.value) || 0,
                                                    available_weight: parseInt(e.target.value) || 0
                                                }
                                            })}
                                            className="rounded-sm"
                                        />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Volume (m³)</Label>
                                        <Input
                                            type="number"
                                            placeholder="100"
                                            value={formData.capacity.total_volume}
                                            onChange={(e) => setFormData({ 
                                                ...formData, 
                                                capacity: { 
                                                    ...formData.capacity, 
                                                    total_volume: parseInt(e.target.value) || 0,
                                                    available_volume: parseInt(e.target.value) || 0
                                                }
                                            })}
                                            className="rounded-sm"
                                        />
                                    </div>
                                </div>

                                <div className="space-y-2">
                                    <Label>Description</Label>
                                    <Textarea
                                        placeholder="Additional details about your asset..."
                                        value={formData.description}
                                        onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                                        className="rounded-sm"
                                    />
                                </div>

                                <Button 
                                    type="submit" 
                                    className="w-full rounded-sm bg-emerald-600 hover:bg-emerald-700"
                                    disabled={submitting}
                                    data-testid="asset-submit-btn"
                                >
                                    {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Add Asset'}
                                </Button>
                            </form>
                        </DialogContent>
                    </Dialog>
                </div>

                {/* Assets Grid */}
                {loading ? (
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                        {[1, 2, 3].map(i => (
                            <div key={i} className="h-48 bg-muted rounded-sm animate-pulse" />
                        ))}
                    </div>
                ) : assets.length === 0 ? (
                    <Card className="rounded-sm">
                        <CardContent className="flex flex-col items-center justify-center py-12">
                            <Truck className="w-12 h-12 text-muted-foreground mb-4" />
                            <h3 className="font-heading font-bold text-lg mb-2">No Assets Yet</h3>
                            <p className="text-muted-foreground text-center mb-4">
                                Add your first truck, warehouse, or bike to start earning.
                            </p>
                            <Button 
                                className="rounded-sm bg-emerald-600 hover:bg-emerald-700"
                                onClick={() => setDialogOpen(true)}
                            >
                                <Plus className="w-4 h-4 mr-2" />
                                Add Your First Asset
                            </Button>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                        {assets.map((asset) => {
                            const Icon = assetTypeIcons[asset.asset_type] || Package;
                            return (
                                <Card key={asset.id} className="rounded-sm asset-card" data-testid="asset-card">
                                    <CardHeader className="pb-3">
                                        <div className="flex items-start justify-between">
                                            <div className="flex items-center gap-3">
                                                <div className="w-10 h-10 rounded-sm bg-emerald-100 flex items-center justify-center">
                                                    <Icon className="w-5 h-5 text-emerald-600" />
                                                </div>
                                                <div>
                                                    <CardTitle className="text-base">{asset.name}</CardTitle>
                                                    <p className="text-sm text-muted-foreground">
                                                        {assetTypeLabels[asset.asset_type]}
                                                        {asset.wheeler_type && ` (${asset.wheeler_type}W)`}
                                                    </p>
                                                </div>
                                            </div>
                                            <DropdownMenu>
                                                <DropdownMenuTrigger asChild>
                                                    <Button variant="ghost" size="icon" className="h-8 w-8">
                                                        <MoreVertical className="w-4 h-4" />
                                                    </Button>
                                                </DropdownMenuTrigger>
                                                <DropdownMenuContent align="end">
                                                    <DropdownMenuItem onClick={() => handleStatusChange(asset.id, 'available')}>
                                                        Set Available
                                                    </DropdownMenuItem>
                                                    <DropdownMenuItem onClick={() => handleStatusChange(asset.id, 'busy')}>
                                                        Set Busy
                                                    </DropdownMenuItem>
                                                    <DropdownMenuItem onClick={() => handleStatusChange(asset.id, 'maintenance')}>
                                                        Set Maintenance
                                                    </DropdownMenuItem>
                                                    <DropdownMenuItem 
                                                        onClick={() => handleDelete(asset.id)}
                                                        className="text-red-600"
                                                    >
                                                        <Trash2 className="w-4 h-4 mr-2" />
                                                        Delete
                                                    </DropdownMenuItem>
                                                </DropdownMenuContent>
                                            </DropdownMenu>
                                        </div>
                                    </CardHeader>
                                    <CardContent className="space-y-3">
                                        <div className="flex items-center gap-2 text-sm">
                                            <MapPin className="w-4 h-4 text-muted-foreground" />
                                            <span>{asset.location.city}, {asset.location.state}</span>
                                        </div>
                                        
                                        <div className="flex items-center justify-between">
                                            <Badge 
                                                variant="outline" 
                                                className={
                                                    asset.status === 'available' ? 'bg-green-50 text-green-700 border-green-200' :
                                                    asset.status === 'busy' ? 'bg-amber-50 text-amber-700 border-amber-200' :
                                                    'bg-slate-50 text-slate-700 border-slate-200'
                                                }
                                            >
                                                {asset.status}
                                            </Badge>
                                            {asset.is_trusted && (
                                                <Badge className="badge-gold">
                                                    <Shield className="w-3 h-3 mr-1" />
                                                    Trusted
                                                </Badge>
                                            )}
                                        </div>

                                        <div className="flex justify-between text-sm pt-2 border-t">
                                            <span className="text-muted-foreground">Capacity</span>
                                            <span className="font-medium">{asset.capacity.total_weight} kg</span>
                                        </div>
                                        
                                        {asset.price_per_km && (
                                            <div className="flex justify-between text-sm">
                                                <span className="text-muted-foreground">Rate</span>
                                                <span className="font-medium">{formatNaira(asset.price_per_km)}/km</span>
                                            </div>
                                        )}
                                        {asset.price_per_day && (
                                            <div className="flex justify-between text-sm">
                                                <span className="text-muted-foreground">Rate</span>
                                                <span className="font-medium">{formatNaira(asset.price_per_day)}/day</span>
                                            </div>
                                        )}
                                    </CardContent>
                                </Card>
                            );
                        })}
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
