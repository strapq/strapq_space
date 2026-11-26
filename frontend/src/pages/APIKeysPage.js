import { useState, useEffect } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { 
    Plus, 
    Key, 
    Copy,
    Trash2,
    Shield,
    Loader2,
    CheckCircle2,
    AlertCircle
} from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function APIKeysPage() {
    const [apiKeys, setApiKeys] = useState([]);
    const [loading, setLoading] = useState(true);
    const [dialogOpen, setDialogOpen] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [formData, setFormData] = useState({
        name: '',
        platform: ''
    });

    useEffect(() => {
        fetchApiKeys();
    }, []);

    const fetchApiKeys = async () => {
        try {
            const response = await axios.get(`${API}/api-keys`);
            setApiKeys(response.data);
        } catch (error) {
            console.error('Error fetching API keys:', error);
            toast.error('Failed to load API keys');
        } finally {
            setLoading(false);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!formData.name || !formData.platform) {
            toast.error('Please fill in all fields');
            return;
        }

        setSubmitting(true);
        try {
            await axios.post(`${API}/api-keys`, formData);
            toast.success('API Key created successfully!');
            setDialogOpen(false);
            fetchApiKeys();
            setFormData({ name: '', platform: '' });
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to create API key');
        } finally {
            setSubmitting(false);
        }
    };

    const handleDelete = async (keyId) => {
        if (!window.confirm('Are you sure you want to delete this API key?')) return;

        try {
            await axios.delete(`${API}/api-keys/${keyId}`);
            toast.success('API Key deleted');
            fetchApiKeys();
        } catch (error) {
            toast.error('Failed to delete API key');
        }
    };

    const handleToggleTrusted = async (keyId, enabled) => {
        try {
            const response = await axios.put(`${API}/api-keys/${keyId}/settings`, { trusted_partners_only: enabled });
            toast.success(`Trusted Partners Only: ${response.data.trusted_partners_only ? 'Enabled' : 'Disabled'}`);
            fetchApiKeys();
        } catch (error) {
            toast.error('Failed to update setting');
        }
    };

    const copyToClipboard = (text) => {
        navigator.clipboard.writeText(text);
        toast.success('Copied to clipboard!');
    };

    const maskKey = (key) => {
        return key.substring(0, 12) + '...' + key.substring(key.length - 8);
    };

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="api-keys-title">API Keys</h1>
                        <p className="text-muted-foreground mt-1">
                            Manage your e-commerce integrations
                        </p>
                    </div>
                    <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
                        <DialogTrigger asChild>
                            <Button className="rounded-sm" data-testid="create-api-key-btn">
                                <Plus className="w-4 h-4 mr-2" />
                                Create API Key
                            </Button>
                        </DialogTrigger>
                        <DialogContent className="max-w-md">
                            <DialogHeader>
                                <DialogTitle className="font-heading">Create New API Key</DialogTitle>
                            </DialogHeader>
                            <form onSubmit={handleSubmit} className="space-y-4 mt-4">
                                <div className="space-y-2">
                                    <Label>Key Name *</Label>
                                    <Input
                                        placeholder="e.g., My Shopify Store"
                                        value={formData.name}
                                        onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                                        className="rounded-sm"
                                        data-testid="api-key-name-input"
                                    />
                                </div>

                                <div className="space-y-2">
                                    <Label>Platform *</Label>
                                    <Select
                                        value={formData.platform}
                                        onValueChange={(value) => setFormData({ ...formData, platform: value })}
                                    >
                                        <SelectTrigger className="rounded-sm" data-testid="api-key-platform-select">
                                            <SelectValue placeholder="Select platform" />
                                        </SelectTrigger>
                                        <SelectContent>
                                            <SelectItem value="shopify">Shopify</SelectItem>
                                            <SelectItem value="woocommerce">WooCommerce</SelectItem>
                                            <SelectItem value="magento">Magento</SelectItem>
                                            <SelectItem value="custom">Custom Integration</SelectItem>
                                        </SelectContent>
                                    </Select>
                                </div>

                                <Button 
                                    type="submit" 
                                    className="w-full rounded-sm"
                                    disabled={submitting}
                                    data-testid="api-key-submit-btn"
                                >
                                    {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Create API Key'}
                                </Button>
                            </form>
                        </DialogContent>
                    </Dialog>
                </div>

                {/* Info Card */}
                <Card className="rounded-sm bg-blue-50 border-blue-200">
                    <CardContent className="p-4">
                        <div className="flex gap-3">
                            <AlertCircle className="w-5 h-5 text-blue-600 flex-shrink-0 mt-0.5" />
                            <div>
                                <h4 className="font-medium text-blue-900">E-Commerce Integration</h4>
                                <p className="text-sm text-blue-700 mt-1">
                                    Use these API keys to integrate strapQ with your e-commerce platform. 
                                    Orders placed on your store will automatically be routed through strapQ for fulfillment.
                                </p>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                {/* API Keys List */}
                {loading ? (
                    <div className="space-y-4">
                        {[1, 2].map(i => (
                            <div key={i} className="h-32 bg-muted rounded-sm animate-pulse" />
                        ))}
                    </div>
                ) : apiKeys.length === 0 ? (
                    <Card className="rounded-sm">
                        <CardContent className="flex flex-col items-center justify-center py-12">
                            <Key className="w-12 h-12 text-muted-foreground mb-4" />
                            <h3 className="font-heading font-bold text-lg mb-2">No API Keys</h3>
                            <p className="text-muted-foreground text-center mb-4">
                                Create an API key to integrate with your e-commerce platform.
                            </p>
                            <Button 
                                className="rounded-sm"
                                onClick={() => setDialogOpen(true)}
                            >
                                <Plus className="w-4 h-4 mr-2" />
                                Create Your First Key
                            </Button>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="space-y-4">
                        {apiKeys.map((apiKey) => (
                            <Card key={apiKey.id} className="rounded-sm" data-testid="api-key-card">
                                <CardContent className="p-6">
                                    <div className="flex flex-col lg:flex-row lg:items-center gap-4">
                                        <div className="flex-1 space-y-3">
                                            <div className="flex items-center gap-3">
                                                <div className="w-10 h-10 rounded-sm bg-primary/10 flex items-center justify-center">
                                                    <Key className="w-5 h-5 text-primary" />
                                                </div>
                                                <div>
                                                    <h3 className="font-medium">{apiKey.name}</h3>
                                                    <p className="text-sm text-muted-foreground capitalize">{apiKey.platform}</p>
                                                </div>
                                            </div>

                                            <div className="flex items-center gap-2">
                                                <code className="font-mono text-sm bg-muted px-3 py-1.5 rounded flex-1 truncate">
                                                    {maskKey(apiKey.key)}
                                                </code>
                                                <Button 
                                                    variant="ghost" 
                                                    size="icon" 
                                                    onClick={() => copyToClipboard(apiKey.key)}
                                                    className="h-8 w-8"
                                                    data-testid="copy-api-key-btn"
                                                >
                                                    <Copy className="w-4 h-4" />
                                                </Button>
                                            </div>
                                        </div>

                                        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4">
                                            <div className="flex items-center gap-3 p-3 bg-secondary rounded-sm">
                                                <Shield className="w-4 h-4 text-muted-foreground" />
                                                <div className="text-sm">
                                                    <div className="text-muted-foreground">Trusted Partners Only</div>
                                                </div>
                                                <Switch
                                                    checked={apiKey.trusted_partners_only}
                                                    onCheckedChange={(checked) => handleToggleTrusted(apiKey.id, checked)}
                                                    data-testid="trusted-toggle"
                                                />
                                            </div>

                                            <div className="flex items-center gap-2">
                                                <Badge variant={apiKey.is_active ? 'default' : 'secondary'}>
                                                    {apiKey.is_active ? (
                                                        <>
                                                            <CheckCircle2 className="w-3 h-3 mr-1" />
                                                            Active
                                                        </>
                                                    ) : 'Inactive'}
                                                </Badge>
                                                <Button 
                                                    variant="ghost" 
                                                    size="icon"
                                                    onClick={() => handleDelete(apiKey.id)}
                                                    className="h-8 w-8 text-red-600 hover:text-red-700 hover:bg-red-50"
                                                >
                                                    <Trash2 className="w-4 h-4" />
                                                </Button>
                                            </div>
                                        </div>
                                    </div>
                                </CardContent>
                            </Card>
                        ))}
                    </div>
                )}

                {/* Documentation */}
                <Card className="rounded-sm">
                    <CardHeader>
                        <CardTitle>Quick Integration Guide</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-4">
                        <div className="space-y-2">
                            <h4 className="font-medium">1. Get Your API Key</h4>
                            <p className="text-sm text-muted-foreground">
                                Create an API key above and copy it to your clipboard.
                            </p>
                        </div>
                        <div className="space-y-2">
                            <h4 className="font-medium">2. Configure Your Platform</h4>
                            <p className="text-sm text-muted-foreground">
                                Add the API key to your e-commerce platform settings or use our webhook endpoint.
                            </p>
                        </div>
                        <div className="space-y-2">
                            <h4 className="font-medium">3. Create shipments</h4>
                            <p className="text-sm text-muted-foreground">
                                POST to <code className="bg-muted px-1.5 py-0.5 rounded text-xs">/v1/shipments</code> with your key in the{' '}
                                <code className="bg-muted px-1.5 py-0.5 rounded text-xs">X-API-Key</code> header. We geocode the addresses,
                                price the delivery and start finding riders straight away (<code className="bg-muted px-1.5 py-0.5 rounded text-xs">dispatch: true</code>).
                                Marketplaces: register each vendor once with{' '}
                                <code className="bg-muted px-1.5 py-0.5 rounded text-xs">PUT /v1/stores/by-external/{'{vendor_id}'}</code>, then send{' '}
                                <code className="bg-muted px-1.5 py-0.5 rounded text-xs">store_external_id</code> instead of a pickup address.
                                Full reference on the <a href="/developers" className="text-primary underline">developer docs</a>.
                            </p>
                        </div>
                        <div className="mt-4 p-4 bg-muted rounded-sm">
                            <pre className="text-xs overflow-x-auto">
{`curl -X POST ${process.env.REACT_APP_BACKEND_URL}/v1/shipments \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: stpq_your_key_here" \\
  -H "X-Idempotency-Key: ORD-1001" \\
  -d '{
    "external_order_id": "ORD-1001",
    "pickup":   {"address": "12 Marina", "city": "Lagos", "state": "Lagos"},
    "delivery": {"address": "15 Allen Avenue", "city": "Ikeja", "state": "Lagos"},
    "recipient": {"name": "Ada Obi", "phone": "08031234567"},
    "items": [{"name": "Shoes", "quantity": 2}],
    "vehicle_type": "motorcycle",
    "offered_price": 2500,
    "dispatch": true
  }'`}
                            </pre>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </DashboardLayout>
    );
}
