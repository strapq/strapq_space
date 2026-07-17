import { useState, useEffect } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { 
    Bell,
    BellOff,
    Plus,
    Trash2,
    MapPin,
    DollarSign,
    Loader2,
    AlertCircle,
    Tag,
    TrendingDown,
    CheckCircle2,
    Clock,
    Leaf,
    Package,
    Snowflake,
    Sun
} from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Nigerian cities
const NIGERIAN_CITIES = [
    'Lagos', 'Ikeja', 'Lekki', 'Victoria Island', 'Surulere', 'Yaba',
    'Abuja', 'Wuse', 'Garki', 'Maitama',
    'Port Harcourt', 'Kano', 'Ibadan', 'Kaduna', 'Benin City', 'Enugu'
].sort();

// Storage categories
const STORAGE_CATEGORIES = [
    { value: 'agricultural', label: 'Agricultural', icon: Leaf },
    { value: 'non_agricultural', label: 'Non-Agricultural', icon: Package }
];

const PERISHABLE_TYPES = [
    { value: 'perishable', label: 'Perishable', icon: Snowflake },
    { value: 'non_perishable', label: 'Non-Perishable', icon: Sun }
];

const formatNaira = (amount) => {
    return new Intl.NumberFormat('en-NG', {
        style: 'currency',
        currency: 'NGN',
        minimumFractionDigits: 0
    }).format(amount);
};

export default function PriceAlertsPage() {
    const [alerts, setAlerts] = useState([]);
    const [loading, setLoading] = useState(true);
    const [dialogOpen, setDialogOpen] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [formData, setFormData] = useState({
        city: '',
        state: '',
        storage_category: '',
        perishable_type: '',
        max_price_per_slot: ''
    });

    useEffect(() => {
        fetchAlerts();
    }, []);

    const fetchAlerts = async () => {
        try {
            const response = await axios.get(`${API}/price-alerts`);
            setAlerts(response.data);
        } catch (error) {
            console.error('Error fetching alerts:', error);
            toast.error('Failed to load price alerts');
        } finally {
            setLoading(false);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!formData.storage_category || !formData.perishable_type || !formData.max_price_per_slot) {
            toast.error('Please fill in all required fields');
            return;
        }

        setSubmitting(true);
        try {
            await axios.post(`${API}/price-alerts`, {
                ...formData,
                max_price_per_slot: parseFloat(formData.max_price_per_slot)
            });
            toast.success('Price alert created!');
            setDialogOpen(false);
            fetchAlerts();
            setFormData({
                city: '',
                state: '',
                storage_category: '',
                perishable_type: '',
                max_price_per_slot: ''
            });
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to create alert');
        } finally {
            setSubmitting(false);
        }
    };

    const handleToggle = async (alertId, currentStatus) => {
        try {
            await axios.put(`${API}/price-alerts/${alertId}/toggle`);
            toast.success(`Alert ${currentStatus ? 'paused' : 'activated'}`);
            fetchAlerts();
        } catch (error) {
            toast.error('Failed to update alert');
        }
    };

    const handleDelete = async (alertId) => {
        if (!window.confirm('Are you sure you want to delete this alert?')) return;

        try {
            await axios.delete(`${API}/price-alerts/${alertId}`);
            toast.success('Alert deleted');
            fetchAlerts();
        } catch (error) {
            toast.error('Failed to delete alert');
        }
    };

    const getCategoryIcon = (category) => {
        const cat = STORAGE_CATEGORIES.find(c => c.value === category);
        return cat ? cat.icon : Package;
    };

    const getPerishableIcon = (type) => {
        const pt = PERISHABLE_TYPES.find(p => p.value === type);
        return pt ? pt.icon : Sun;
    };

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="price-alerts-title">
                            Price Alerts
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            Get notified when storage prices drop below your target
                        </p>
                    </div>
                    <Button 
                        className="rounded-sm" 
                        onClick={() => setDialogOpen(true)}
                        data-testid="create-alert-btn"
                    >
                        <Plus className="w-4 h-4 mr-2" />
                        Create Alert
                    </Button>
                </div>

                {/* Info Card */}
                <Card className="rounded-sm bg-blue-50 border-blue-200">
                    <CardContent className="p-4">
                        <div className="flex gap-3">
                            <TrendingDown className="w-5 h-5 text-blue-600 flex-shrink-0 mt-0.5" />
                            <div>
                                <h4 className="font-medium text-blue-900">How Price Alerts Work</h4>
                                <p className="text-sm text-blue-700 mt-1">
                                    Set your target price per slot for specific storage categories and locations. 
                                    When matching warehouses drop below your threshold, you&apos;ll receive a push notification.
                                </p>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                {/* Stats */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <Card className="rounded-sm">
                        <CardContent className="p-4 flex items-center gap-3">
                            <div className="w-10 h-10 rounded-sm bg-primary/10 flex items-center justify-center">
                                <Bell className="w-5 h-5 text-primary" />
                            </div>
                            <div>
                                <p className="text-sm text-muted-foreground">Total Alerts</p>
                                <p className="font-heading font-bold text-xl">{alerts.length}</p>
                            </div>
                        </CardContent>
                    </Card>
                    <Card className="rounded-sm">
                        <CardContent className="p-4 flex items-center gap-3">
                            <div className="w-10 h-10 rounded-sm bg-green-100 flex items-center justify-center">
                                <CheckCircle2 className="w-5 h-5 text-green-600" />
                            </div>
                            <div>
                                <p className="text-sm text-muted-foreground">Active</p>
                                <p className="font-heading font-bold text-xl">{alerts.filter(a => a.is_active).length}</p>
                            </div>
                        </CardContent>
                    </Card>
                    <Card className="rounded-sm">
                        <CardContent className="p-4 flex items-center gap-3">
                            <div className="w-10 h-10 rounded-sm bg-amber-100 flex items-center justify-center">
                                <Clock className="w-5 h-5 text-amber-600" />
                            </div>
                            <div>
                                <p className="text-sm text-muted-foreground">Total Triggers</p>
                                <p className="font-heading font-bold text-xl">
                                    {alerts.reduce((sum, a) => sum + (a.trigger_count || 0), 0)}
                                </p>
                            </div>
                        </CardContent>
                    </Card>
                </div>

                {/* Alerts List */}
                {loading ? (
                    <div className="space-y-4">
                        {[1, 2, 3].map(i => (
                            <div key={i} className="h-24 bg-muted rounded-sm animate-pulse" />
                        ))}
                    </div>
                ) : alerts.length === 0 ? (
                    <Card className="rounded-sm">
                        <CardContent className="flex flex-col items-center justify-center py-12">
                            <Bell className="w-12 h-12 text-muted-foreground mb-4" />
                            <h3 className="font-heading font-bold text-lg mb-2">No Price Alerts</h3>
                            <p className="text-muted-foreground text-center mb-4">
                                Create an alert to get notified when storage prices drop
                            </p>
                            <Button 
                                className="rounded-sm"
                                onClick={() => setDialogOpen(true)}
                            >
                                <Plus className="w-4 h-4 mr-2" />
                                Create Your First Alert
                            </Button>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="space-y-4">
                        {alerts.map((alert) => {
                            const CategoryIcon = getCategoryIcon(alert.storage_category);
                            const PerishableIcon = getPerishableIcon(alert.perishable_type);
                            
                            return (
                                <Card 
                                    key={alert.id} 
                                    className={`rounded-sm transition-opacity ${!alert.is_active ? 'opacity-60' : ''}`}
                                    data-testid="price-alert-card"
                                >
                                    <CardContent className="p-4">
                                        <div className="flex flex-col sm:flex-row sm:items-center gap-4">
                                            <div className="flex items-center gap-3 flex-1">
                                                <div className={`w-12 h-12 rounded-sm flex items-center justify-center ${
                                                    alert.is_active ? 'bg-primary/10' : 'bg-muted'
                                                }`}>
                                                    {alert.is_active ? (
                                                        <Bell className="w-6 h-6 text-primary" />
                                                    ) : (
                                                        <BellOff className="w-6 h-6 text-muted-foreground" />
                                                    )}
                                                </div>
                                                
                                                <div className="flex-1 min-w-0">
                                                    <div className="flex items-center gap-2 flex-wrap">
                                                        <Badge variant="outline" className="text-xs">
                                                            <CategoryIcon className="w-3 h-3 mr-1" />
                                                            {alert.storage_category === 'agricultural' ? 'Agricultural' : 'Non-Agricultural'}
                                                        </Badge>
                                                        <Badge variant="outline" className="text-xs">
                                                            <PerishableIcon className="w-3 h-3 mr-1" />
                                                            {alert.perishable_type === 'perishable' ? 'Perishable' : 'Non-Perishable'}
                                                        </Badge>
                                                    </div>
                                                    
                                                    <div className="flex items-center gap-4 mt-2 text-sm">
                                                        {alert.city && (
                                                            <span className="flex items-center gap-1 text-muted-foreground">
                                                                <MapPin className="w-3 h-3" />
                                                                {alert.city}{alert.state && `, ${alert.state}`}
                                                            </span>
                                                        )}
                                                        <span className="flex items-center gap-1 font-medium text-green-600">
                                                            <DollarSign className="w-3 h-3" />
                                                            Max: {formatNaira(alert.max_price_per_slot)}/slot
                                                        </span>
                                                    </div>

                                                    {alert.trigger_count > 0 && (
                                                        <p className="text-xs text-muted-foreground mt-1">
                                                            Triggered {alert.trigger_count} time{alert.trigger_count !== 1 ? 's' : ''}
                                                            {alert.last_triggered && ` • Last: ${new Date(alert.last_triggered).toLocaleDateString()}`}
                                                        </p>
                                                    )}
                                                </div>
                                            </div>

                                            <div className="flex items-center gap-3">
                                                <div className="flex items-center gap-2">
                                                    <span className="text-sm text-muted-foreground">
                                                        {alert.is_active ? 'Active' : 'Paused'}
                                                    </span>
                                                    <Switch
                                                        checked={alert.is_active}
                                                        onCheckedChange={() => handleToggle(alert.id, alert.is_active)}
                                                        data-testid="alert-toggle"
                                                    />
                                                </div>
                                                <Button 
                                                    variant="ghost" 
                                                    size="icon"
                                                    className="h-8 w-8 text-red-600 hover:text-red-700 hover:bg-red-50"
                                                    onClick={() => handleDelete(alert.id)}
                                                    data-testid="delete-alert-btn"
                                                >
                                                    <Trash2 className="w-4 h-4" />
                                                </Button>
                                            </div>
                                        </div>
                                    </CardContent>
                                </Card>
                            );
                        })}
                    </div>
                )}
            </div>

            {/* Create Alert Dialog */}
            <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
                <DialogContent className="max-w-md">
                    <DialogHeader>
                        <DialogTitle className="font-heading">Create Price Alert</DialogTitle>
                        <DialogDescription>
                            Set your target price and get notified when matches are found
                        </DialogDescription>
                    </DialogHeader>

                    <form onSubmit={handleSubmit} className="space-y-4 mt-4">
                        {/* Location */}
                        <div className="space-y-2">
                            <Label>Location (Optional)</Label>
                            <Select
                                value={formData.city}
                                onValueChange={(value) => setFormData({ ...formData, city: value })}
                            >
                                <SelectTrigger className="rounded-sm">
                                    <SelectValue placeholder="Any location" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem value="">Any location</SelectItem>
                                    {NIGERIAN_CITIES.map(city => (
                                        <SelectItem key={city} value={city}>{city}</SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>

                        {/* Storage Category */}
                        <div className="space-y-2">
                            <Label>Storage Category *</Label>
                            <Select
                                value={formData.storage_category}
                                onValueChange={(value) => setFormData({ ...formData, storage_category: value })}
                            >
                                <SelectTrigger className="rounded-sm" data-testid="category-select">
                                    <SelectValue placeholder="Select category" />
                                </SelectTrigger>
                                <SelectContent>
                                    {STORAGE_CATEGORIES.map(cat => (
                                        <SelectItem key={cat.value} value={cat.value}>
                                            <div className="flex items-center gap-2">
                                                <cat.icon className="w-4 h-4" />
                                                {cat.label}
                                            </div>
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>

                        {/* Perishable Type */}
                        <div className="space-y-2">
                            <Label>Perishable Type *</Label>
                            <Select
                                value={formData.perishable_type}
                                onValueChange={(value) => setFormData({ ...formData, perishable_type: value })}
                            >
                                <SelectTrigger className="rounded-sm" data-testid="perishable-select">
                                    <SelectValue placeholder="Select type" />
                                </SelectTrigger>
                                <SelectContent>
                                    {PERISHABLE_TYPES.map(type => (
                                        <SelectItem key={type.value} value={type.value}>
                                            <div className="flex items-center gap-2">
                                                <type.icon className="w-4 h-4" />
                                                {type.label}
                                            </div>
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>

                        {/* Max Price */}
                        <div className="space-y-2">
                            <Label>Maximum Price per Slot (₦) *</Label>
                            <div className="relative">
                                <span className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground">₦</span>
                                <Input
                                    type="number"
                                    placeholder="500"
                                    value={formData.max_price_per_slot}
                                    onChange={(e) => setFormData({ ...formData, max_price_per_slot: e.target.value })}
                                    className="pl-8 rounded-sm"
                                    data-testid="max-price-input"
                                />
                            </div>
                            <p className="text-xs text-muted-foreground">
                                You&apos;ll be notified when storage drops below this price per slot (1m²)
                            </p>
                        </div>

                        {/* Preview */}
                        {formData.storage_category && formData.perishable_type && formData.max_price_per_slot && (
                            <div className="p-3 bg-green-50 border border-green-200 rounded-sm">
                                <p className="text-sm text-green-800">
                                    <strong>Alert Preview:</strong> Notify me when{' '}
                                    <span className="font-medium">
                                        {formData.storage_category === 'agricultural' ? 'Agricultural' : 'Non-Agricultural'}
                                    </span>{' '}
                                    <span className="font-medium">
                                        {formData.perishable_type === 'perishable' ? 'Perishable' : 'Non-Perishable'}
                                    </span>{' '}
                                    storage{formData.city && ` in ${formData.city}`} drops below{' '}
                                    <span className="font-medium">{formatNaira(parseFloat(formData.max_price_per_slot))}/slot</span>
                                </p>
                            </div>
                        )}

                        <DialogFooter>
                            <Button 
                                type="button" 
                                variant="outline" 
                                onClick={() => setDialogOpen(false)}
                            >
                                Cancel
                            </Button>
                            <Button 
                                type="submit" 
                                disabled={submitting}
                                className="rounded-sm"
                                data-testid="submit-alert-btn"
                            >
                                {submitting ? (
                                    <Loader2 className="w-4 h-4 animate-spin mr-2" />
                                ) : (
                                    <Bell className="w-4 h-4 mr-2" />
                                )}
                                Create Alert
                            </Button>
                        </DialogFooter>
                    </form>
                </DialogContent>
            </Dialog>
        </DashboardLayout>
    );
}
