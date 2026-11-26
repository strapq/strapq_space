import { useState, useEffect, useCallback } from 'react';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { cn } from '@/lib/utils';
import axios from 'axios';
import {
    ShoppingBag, Plus, Copy, Trash2, ChevronDown, ChevronUp,
    Globe, Key, Webhook, Settings, ExternalLink, Store,
    Loader2, AlertCircle, CheckCircle2, Code2, Users,
    Truck, X, MapPin, Phone
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Jumia / Konga-style marketplaces are multi-vendor (legacy 'jumia' integrations included)
const isMarketplace = (type) => ['multi_vendor', 'jumia', 'marketplace'].includes(type);

const PLATFORM_TYPES = [
    { id: 'single_vendor', label: 'Single Vendor Store', icon: Store, description: 'Your own e-commerce store (e.g., WordPress + WooCommerce)' },
    { id: 'multi_vendor', label: 'Multi-Vendor Marketplace', icon: Users, description: 'Many sellers, one checkout — Jumia / Konga style. Each vendor ships from their own store.' },
    { id: 'shopify', label: 'Shopify', icon: Globe, description: 'Connect your Shopify store' },
    { id: 'woocommerce', label: 'WooCommerce', icon: Globe, description: 'Connect your WooCommerce store' },
];

const ROUTING_OPTIONS = [
    { id: 'cheapest_first', label: 'Cheapest First', description: 'Route to the cheapest available carrier' },
    { id: 'preferred_sequence', label: 'Preferred Sequence', description: 'Route in your carrier roster order' },
];

const COST_BEARER_OPTIONS = [
    { id: 'customer', label: 'Customer Pays', description: 'Delivery cost added at checkout' },
    { id: 'business', label: 'Business Pays', description: 'Deducted from your strapQ wallet' },
];

export default function EcommerceIntegrationsPage() {
    const [integrations, setIntegrations] = useState([]);
    const [loading, setLoading] = useState(true);
    const [showCreate, setShowCreate] = useState(false);
    const [expandedId, setExpandedId] = useState(null);
    const [showApiDocs, setShowApiDocs] = useState(false);

    // Create form state
    const [createForm, setCreateForm] = useState({
        name: '',
        platform_type: '',
        webhook_url: '',
        auto_assign: true,
        default_routing_priority: 'cheapest_first',
        delivery_cost_bearer: 'customer',
    });
    const [creating, setCreating] = useState(false);

    // Vendor management state (for multi-vendor)
    const [vendorForm, setVendorForm] = useState({ vendor_id: '', vendor_name: '', pickup_address: '', pickup_city: '', pickup_state: '', pickup_phone: '' });
    const [vendors, setVendors] = useState({});
    const [addingVendor, setAddingVendor] = useState(null);

    const fetchIntegrations = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/ecommerce/integrations`);
            setIntegrations(res.data.integrations || []);
        } catch (err) {
            if (err.response?.status !== 401) {
                toast.error('Failed to load integrations');
            }
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        fetchIntegrations();
    }, [fetchIntegrations]);

    const handleCreate = async (e) => {
        e.preventDefault();
        if (!createForm.name || !createForm.platform_type) {
            toast.error('Please fill in name and platform type');
            return;
        }
        setCreating(true);
        try {
            const res = await axios.post(`${API}/ecommerce/integrations`, createForm);
            toast.success('Integration created!', { description: 'Your API key has been generated.' });
            setIntegrations(prev => [res.data, ...prev]);
            setShowCreate(false);
            setCreateForm({ name: '', platform_type: '', webhook_url: '', auto_assign: true, default_routing_priority: 'cheapest_first', delivery_cost_bearer: 'customer' });
            setExpandedId(res.data.id);
        } catch (err) {
            toast.error(err.response?.data?.detail || 'Failed to create integration');
        } finally {
            setCreating(false);
        }
    };

    const handleDelete = async (id) => {
        if (!window.confirm('Delete this integration? All API keys will stop working.')) return;
        try {
            await axios.delete(`${API}/ecommerce/integrations/${id}`);
            setIntegrations(prev => prev.filter(i => i.id !== id));
            toast.success('Integration deleted');
        } catch (err) {
            toast.error('Failed to delete integration');
        }
    };

    const fetchVendors = async (integrationId) => {
        try {
            const res = await axios.get(`${API}/ecommerce/integrations/${integrationId}/vendors`);
            setVendors(prev => ({ ...prev, [integrationId]: res.data.vendors || [] }));
        } catch (err) {
            // silently fail
        }
    };

    const handleAddVendor = async (integrationId) => {
        if (!vendorForm.vendor_id || !vendorForm.vendor_name) {
            toast.error('Vendor ID and name are required');
            return;
        }
        try {
            await axios.post(`${API}/ecommerce/integrations/${integrationId}/vendors`, vendorForm);
            toast.success('Vendor added');
            fetchVendors(integrationId);
            setVendorForm({ vendor_id: '', vendor_name: '', pickup_address: '', pickup_city: '', pickup_state: '', pickup_phone: '' });
            setAddingVendor(null);
        } catch (err) {
            toast.error(err.response?.data?.detail || 'Failed to add vendor');
        }
    };

    const copyToClipboard = (text, label) => {
        navigator.clipboard.writeText(text);
        toast.success(`${label} copied to clipboard`);
    };

    const toggleExpand = (id, platformType) => {
        if (expandedId === id) {
            setExpandedId(null);
        } else {
            setExpandedId(id);
            if (isMarketplace(platformType)) {
                fetchVendors(id);
            }
        }
    };

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Recommended integration path (one API for single-vendor and marketplaces) */}
                <div className="rounded-lg border border-primary/20 bg-primary/5 p-4 text-sm" data-testid="ecommerce-recommended-path">
                    <p className="font-medium mb-1">Three ways to send orders to riders</p>
                    <ul className="list-disc pl-5 space-y-1 text-muted-foreground">
                        <li><strong>No code:</strong> paste or upload your orders in <a href="/orders/bulk" className="text-primary underline">Bulk Dispatch</a>.</li>
                        <li><strong>Developers:</strong> create an <a href="/api-keys" className="text-primary underline">API key</a> and call <code>POST /v1/shipments</code> — same API for single stores and marketplaces (<a href="/developers" className="text-primary underline">docs</a>).</li>
                        <li><strong>Marketplaces (Jumia / Konga style):</strong> add each vendor under <a href="/stores" className="text-primary underline">Stores &amp; Pickups</a> (or sync them via <code>PUT /v1/stores/by-external/&#123;vendor_id&#125;</code>) so every shipment is collected from the right seller.</li>
                    </ul>
                    <p className="text-xs text-muted-foreground mt-2">The integrations below use the older <code>/api/ecommerce</code> endpoints, which still work but won't get new features.</p>
                </div>
                {/* Header */}
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl md:text-3xl flex items-center gap-3">
                            <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center">
                                <ShoppingBag className="w-5 h-5 text-white" />
                            </div>
                            E-Commerce Integrations
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            Connect your online store to strapQ for automated delivery routing.
                            <span className="text-xs ml-2 text-amber-600 font-medium">Optional feature</span>
                        </p>
                    </div>
                    <div className="flex gap-2">
                        <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setShowApiDocs(!showApiDocs)}
                        >
                            <Code2 className="w-4 h-4 mr-2" />
                            API Docs
                        </Button>
                        <Button onClick={() => setShowCreate(true)} className="bg-gradient-to-r from-violet-600 to-purple-600">
                            <Plus className="w-4 h-4 mr-2" />
                            New Integration
                        </Button>
                    </div>
                </div>

                {/* Info Banner */}
                <div className="bg-gradient-to-r from-violet-50 to-purple-50 border border-violet-200 rounded-xl p-4">
                    <div className="flex items-start gap-3">
                        <AlertCircle className="w-5 h-5 text-violet-600 mt-0.5 flex-shrink-0" />
                        <div className="text-sm text-violet-800">
                            <p className="font-medium mb-1">How it works</p>
                            <p className="opacity-80">
                                Create an integration to get API keys. Your e-commerce platform sends orders to strapQ via API, 
                                and we auto-route them to your carrier roster. You can configure routing priority and who pays for delivery.
                            </p>
                        </div>
                    </div>
                </div>

                {/* API Docs Panel */}
                {showApiDocs && (
                    <div className="bg-card border rounded-xl p-6 space-y-4">
                        <div className="flex items-center justify-between">
                            <h3 className="font-semibold text-lg flex items-center gap-2">
                                <Code2 className="w-5 h-5" />
                                API Reference
                            </h3>
                            <Button variant="ghost" size="sm" onClick={() => setShowApiDocs(false)}>
                                <X className="w-4 h-4" />
                            </Button>
                        </div>
                        <div className="space-y-3">
                            <div className="bg-muted/50 rounded-lg p-4">
                                <p className="text-xs font-medium text-muted-foreground mb-2">CREATE ORDER</p>
                                <code className="text-sm block bg-background p-3 rounded-md border overflow-x-auto whitespace-pre">{`POST ${process.env.REACT_APP_BACKEND_URL}/api/ecommerce/orders
Header: X-Api-Key: your_api_key

{
  "items": [
    { "name": "Rice Bag", "quantity": 2, "weight_kg": 50 }
  ],
  "pickup_address": "12 Allen Ave, Ikeja",
  "pickup_city": "Lagos",
  "pickup_state": "Lagos",
  "delivery_address": "5 Broad St, Marina",
  "delivery_city": "Lagos",
  "delivery_state": "Lagos",
  "customer_name": "John Doe",
  "customer_phone": "+2348012345678"
}`}</code>
                            </div>
                            <div className="bg-muted/50 rounded-lg p-4">
                                <p className="text-xs font-medium text-muted-foreground mb-2">GET DELIVERY RATES</p>
                                <code className="text-sm block bg-background p-3 rounded-md border overflow-x-auto whitespace-pre">{`POST ${process.env.REACT_APP_BACKEND_URL}/api/ecommerce/rates
Header: X-Api-Key: your_api_key

{
  "items": [{ "name": "Laptop", "quantity": 1, "weight_kg": 3 }],
  "pickup_city": "Lagos",
  "delivery_city": "Abuja"
}`}</code>
                            </div>
                            <div className="bg-muted/50 rounded-lg p-4">
                                <p className="text-xs font-medium text-muted-foreground mb-2">TRACK ORDER</p>
                                <code className="text-sm block bg-background p-3 rounded-md border overflow-x-auto whitespace-pre">{`GET ${process.env.REACT_APP_BACKEND_URL}/api/ecommerce/orders/{external_order_id}
Header: X-Api-Key: your_api_key`}</code>
                            </div>
                        </div>
                    </div>
                )}

                {/* Create Integration Modal/Form */}
                {showCreate && (
                    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={() => setShowCreate(false)}>
                        <div className="bg-card rounded-2xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
                            <div className="p-6 border-b">
                                <h2 className="font-heading font-bold text-xl">New Integration</h2>
                                <p className="text-sm text-muted-foreground mt-1">Connect your e-commerce platform to strapQ</p>
                            </div>
                            <form onSubmit={handleCreate} className="p-6 space-y-5">
                                {/* Store Name */}
                                <div className="space-y-2">
                                    <Label htmlFor="integ-name">Store / Platform Name</Label>
                                    <Input
                                        id="integ-name"
                                        placeholder="e.g., My Shopify Store"
                                        value={createForm.name}
                                        onChange={e => setCreateForm(f => ({ ...f, name: e.target.value }))}
                                        required
                                    />
                                </div>

                                {/* Platform Type */}
                                <div className="space-y-2">
                                    <Label>Platform Type</Label>
                                    <div className="grid gap-2">
                                        {PLATFORM_TYPES.map(pt => {
                                            const Icon = pt.icon;
                                            const selected = createForm.platform_type === pt.id;
                                            return (
                                                <button
                                                    key={pt.id}
                                                    type="button"
                                                    onClick={() => setCreateForm(f => ({ ...f, platform_type: pt.id }))}
                                                    className={cn(
                                                        "flex items-center gap-3 p-3 rounded-lg border transition-all text-left",
                                                        selected
                                                            ? "border-violet-500 bg-violet-50 ring-1 ring-violet-500"
                                                            : "border-border hover:border-violet-300 hover:bg-violet-50/50"
                                                    )}
                                                >
                                                    <Icon className={cn("w-5 h-5 flex-shrink-0", selected ? "text-violet-600" : "text-muted-foreground")} />
                                                    <div>
                                                        <div className={cn("font-medium text-sm", selected && "text-violet-700")}>{pt.label}</div>
                                                        <div className="text-xs text-muted-foreground">{pt.description}</div>
                                                    </div>
                                                    {selected && <CheckCircle2 className="w-5 h-5 text-violet-600 ml-auto flex-shrink-0" />}
                                                </button>
                                            );
                                        })}
                                    </div>
                                </div>

                                {/* Webhook URL */}
                                <div className="space-y-2">
                                    <Label htmlFor="webhook-url">Webhook URL <span className="text-muted-foreground text-xs">(optional)</span></Label>
                                    <Input
                                        id="webhook-url"
                                        placeholder="https://yourstore.com/strapq-webhook"
                                        value={createForm.webhook_url}
                                        onChange={e => setCreateForm(f => ({ ...f, webhook_url: e.target.value }))}
                                    />
                                    <p className="text-xs text-muted-foreground">We'll POST order status updates to this URL</p>
                                </div>

                                {/* Routing Priority */}
                                <div className="space-y-2">
                                    <Label>Routing Priority</Label>
                                    <div className="grid grid-cols-2 gap-2">
                                        {ROUTING_OPTIONS.map(opt => (
                                            <button
                                                key={opt.id}
                                                type="button"
                                                onClick={() => setCreateForm(f => ({ ...f, default_routing_priority: opt.id }))}
                                                className={cn(
                                                    "p-3 rounded-lg border text-left transition-all",
                                                    createForm.default_routing_priority === opt.id
                                                        ? "border-violet-500 bg-violet-50"
                                                        : "border-border hover:border-violet-300"
                                                )}
                                            >
                                                <div className="font-medium text-sm">{opt.label}</div>
                                                <div className="text-xs text-muted-foreground mt-0.5">{opt.description}</div>
                                            </button>
                                        ))}
                                    </div>
                                </div>

                                {/* Cost Bearer */}
                                <div className="space-y-2">
                                    <Label>Delivery Cost Bearer</Label>
                                    <div className="grid grid-cols-2 gap-2">
                                        {COST_BEARER_OPTIONS.map(opt => (
                                            <button
                                                key={opt.id}
                                                type="button"
                                                onClick={() => setCreateForm(f => ({ ...f, delivery_cost_bearer: opt.id }))}
                                                className={cn(
                                                    "p-3 rounded-lg border text-left transition-all",
                                                    createForm.delivery_cost_bearer === opt.id
                                                        ? "border-violet-500 bg-violet-50"
                                                        : "border-border hover:border-violet-300"
                                                )}
                                            >
                                                <div className="font-medium text-sm">{opt.label}</div>
                                                <div className="text-xs text-muted-foreground mt-0.5">{opt.description}</div>
                                            </button>
                                        ))}
                                    </div>
                                </div>

                                {/* Actions */}
                                <div className="flex gap-3 pt-2">
                                    <Button type="button" variant="outline" className="flex-1" onClick={() => setShowCreate(false)}>
                                        Cancel
                                    </Button>
                                    <Button type="submit" className="flex-1 bg-gradient-to-r from-violet-600 to-purple-600" disabled={creating}>
                                        {creating ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Plus className="w-4 h-4 mr-2" />}
                                        Create Integration
                                    </Button>
                                </div>
                            </form>
                        </div>
                    </div>
                )}

                {/* Integrations List */}
                {loading ? (
                    <div className="flex items-center justify-center py-20">
                        <Loader2 className="w-6 h-6 animate-spin text-violet-600" />
                    </div>
                ) : integrations.length === 0 ? (
                    <div className="text-center py-20 bg-card border rounded-xl">
                        <ShoppingBag className="w-12 h-12 mx-auto text-muted-foreground/40 mb-4" />
                        <h3 className="font-medium text-lg text-muted-foreground">No integrations yet</h3>
                        <p className="text-sm text-muted-foreground/70 mt-1 max-w-sm mx-auto">
                            Connect your online store to get API keys for automated delivery routing. This is completely optional.
                        </p>
                        <Button onClick={() => setShowCreate(true)} className="mt-4 bg-gradient-to-r from-violet-600 to-purple-600">
                            <Plus className="w-4 h-4 mr-2" />
                            Create Your First Integration
                        </Button>
                    </div>
                ) : (
                    <div className="space-y-4">
                        {integrations.map(integ => {
                            const isExpanded = expandedId === integ.id;
                            const platformLabel = PLATFORM_TYPES.find(p => p.id === integ.platform_type)?.label || integ.platform_type;
                            
                            return (
                                <div key={integ.id} className="bg-card border rounded-xl overflow-hidden transition-shadow hover:shadow-md">
                                    {/* Card Header */}
                                    <div
                                        className="flex items-center justify-between p-5 cursor-pointer"
                                        onClick={() => toggleExpand(integ.id, integ.platform_type)}
                                    >
                                        <div className="flex items-center gap-4">
                                            <div className={cn(
                                                "w-10 h-10 rounded-lg flex items-center justify-center",
                                                integ.is_active
                                                    ? "bg-gradient-to-br from-violet-500 to-purple-600"
                                                    : "bg-muted"
                                            )}>
                                                <Store className="w-5 h-5 text-white" />
                                            </div>
                                            <div>
                                                <h3 className="font-semibold">{integ.name}</h3>
                                                <div className="flex items-center gap-2 mt-0.5">
                                                    <Badge variant="outline" className="text-xs">{platformLabel}</Badge>
                                                    <span className="text-xs text-muted-foreground">
                                                        {integ.total_orders || 0} orders
                                                    </span>
                                                    <Badge className={cn("text-xs", integ.is_active ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700")}>
                                                        {integ.is_active ? 'Active' : 'Inactive'}
                                                    </Badge>
                                                </div>
                                            </div>
                                        </div>
                                        <div className="flex items-center gap-2">
                                            <Button
                                                variant="ghost"
                                                size="icon"
                                                className="text-red-500 hover:text-red-700 hover:bg-red-50"
                                                onClick={(e) => { e.stopPropagation(); handleDelete(integ.id); }}
                                            >
                                                <Trash2 className="w-4 h-4" />
                                            </Button>
                                            {isExpanded ? <ChevronUp className="w-5 h-5 text-muted-foreground" /> : <ChevronDown className="w-5 h-5 text-muted-foreground" />}
                                        </div>
                                    </div>

                                    {/* Expanded Details */}
                                    {isExpanded && (
                                        <div className="border-t px-5 pb-5 pt-4 space-y-5">
                                            {/* API Credentials */}
                                            <div className="space-y-3">
                                                <h4 className="font-medium text-sm flex items-center gap-2">
                                                    <Key className="w-4 h-4 text-violet-600" />
                                                    API Credentials
                                                </h4>
                                                <div className="grid gap-2">
                                                    <div className="flex items-center gap-2 bg-muted/50 rounded-lg p-3">
                                                        <span className="text-xs text-muted-foreground w-20 flex-shrink-0">API Key</span>
                                                        <code className="text-xs flex-1 truncate font-mono">{integ.api_key}</code>
                                                        <Button size="sm" variant="ghost" onClick={() => copyToClipboard(integ.api_key, 'API Key')}>
                                                            <Copy className="w-3.5 h-3.5" />
                                                        </Button>
                                                    </div>
                                                    {integ.api_secret && (
                                                        <div className="flex items-center gap-2 bg-muted/50 rounded-lg p-3">
                                                            <span className="text-xs text-muted-foreground w-20 flex-shrink-0">Secret</span>
                                                            <code className="text-xs flex-1 truncate font-mono">{'•'.repeat(20)}</code>
                                                            <Button size="sm" variant="ghost" onClick={() => copyToClipboard(integ.api_secret, 'API Secret')}>
                                                                <Copy className="w-3.5 h-3.5" />
                                                            </Button>
                                                        </div>
                                                    )}
                                                </div>
                                            </div>

                                            {/* Settings */}
                                            <div className="space-y-3">
                                                <h4 className="font-medium text-sm flex items-center gap-2">
                                                    <Settings className="w-4 h-4 text-violet-600" />
                                                    Routing Settings
                                                </h4>
                                                <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                                                    <div className="bg-muted/50 rounded-lg p-3">
                                                        <div className="text-xs text-muted-foreground">Routing</div>
                                                        <div className="text-sm font-medium mt-0.5">
                                                            {integ.default_routing_priority === 'cheapest_first' ? 'Cheapest First' : 'Preferred Sequence'}
                                                        </div>
                                                    </div>
                                                    <div className="bg-muted/50 rounded-lg p-3">
                                                        <div className="text-xs text-muted-foreground">Cost Bearer</div>
                                                        <div className="text-sm font-medium mt-0.5">
                                                            {integ.delivery_cost_bearer === 'customer' ? 'Customer' : 'Business'}
                                                        </div>
                                                    </div>
                                                    <div className="bg-muted/50 rounded-lg p-3">
                                                        <div className="text-xs text-muted-foreground">Auto-Assign</div>
                                                        <div className="text-sm font-medium mt-0.5">
                                                            {integ.auto_assign ? 'Enabled' : 'Disabled'}
                                                        </div>
                                                    </div>
                                                </div>
                                            </div>

                                            {/* Webhook */}
                                            {integ.webhook_url && (
                                                <div className="space-y-2">
                                                    <h4 className="font-medium text-sm flex items-center gap-2">
                                                        <Webhook className="w-4 h-4 text-violet-600" />
                                                        Webhook
                                                    </h4>
                                                    <div className="flex items-center gap-2 bg-muted/50 rounded-lg p-3">
                                                        <code className="text-xs flex-1 truncate font-mono">{integ.webhook_url}</code>
                                                        <a href={integ.webhook_url} target="_blank" rel="noreferrer">
                                                            <ExternalLink className="w-3.5 h-3.5 text-muted-foreground" />
                                                        </a>
                                                    </div>
                                                </div>
                                            )}

                                            {/* Vendors (multi-vendor only) */}
                                            {isMarketplace(integ.platform_type) && (
                                                <div className="space-y-3">
                                                    <div className="flex items-center justify-between">
                                                        <h4 className="font-medium text-sm flex items-center gap-2">
                                                            <Users className="w-4 h-4 text-violet-600" />
                                                            Vendors ({(vendors[integ.id] || []).length})
                                                        </h4>
                                                        <Button size="sm" variant="outline" onClick={() => setAddingVendor(addingVendor === integ.id ? null : integ.id)}>
                                                            <Plus className="w-3.5 h-3.5 mr-1" />
                                                            Add Vendor
                                                        </Button>
                                                    </div>

                                                    {addingVendor === integ.id && (
                                                        <div className="bg-violet-50 border border-violet-200 rounded-lg p-4 space-y-3">
                                                            <div className="grid grid-cols-2 gap-3">
                                                                <div>
                                                                    <Label className="text-xs">Vendor ID</Label>
                                                                    <Input size="sm" placeholder="vendor-001" value={vendorForm.vendor_id}
                                                                        onChange={e => setVendorForm(f => ({ ...f, vendor_id: e.target.value }))} />
                                                                </div>
                                                                <div>
                                                                    <Label className="text-xs">Vendor Name</Label>
                                                                    <Input size="sm" placeholder="Vendor Name" value={vendorForm.vendor_name}
                                                                        onChange={e => setVendorForm(f => ({ ...f, vendor_name: e.target.value }))} />
                                                                </div>
                                                            </div>
                                                            <div className="grid grid-cols-2 gap-3">
                                                                <div>
                                                                    <Label className="text-xs">Pickup City</Label>
                                                                    <Input size="sm" placeholder="Lagos" value={vendorForm.pickup_city}
                                                                        onChange={e => setVendorForm(f => ({ ...f, pickup_city: e.target.value }))} />
                                                                </div>
                                                                <div>
                                                                    <Label className="text-xs">Pickup Phone</Label>
                                                                    <Input size="sm" placeholder="+234..." value={vendorForm.pickup_phone}
                                                                        onChange={e => setVendorForm(f => ({ ...f, pickup_phone: e.target.value }))} />
                                                                </div>
                                                            </div>
                                                            <div className="flex gap-2">
                                                                <Button size="sm" variant="outline" onClick={() => setAddingVendor(null)}>Cancel</Button>
                                                                <Button size="sm" className="bg-violet-600" onClick={() => handleAddVendor(integ.id)}>Add</Button>
                                                            </div>
                                                        </div>
                                                    )}

                                                    {(vendors[integ.id] || []).length > 0 && (
                                                        <div className="space-y-2">
                                                            {vendors[integ.id].map(v => (
                                                                <div key={v.id} className="flex items-center gap-3 bg-muted/50 rounded-lg p-3">
                                                                    <Store className="w-4 h-4 text-muted-foreground" />
                                                                    <div className="flex-1 min-w-0">
                                                                        <div className="font-medium text-sm">{v.vendor_name}</div>
                                                                        <div className="text-xs text-muted-foreground flex items-center gap-2">
                                                                            <span>ID: {v.vendor_id}</span>
                                                                            {v.pickup_city && (
                                                                                <span className="flex items-center gap-0.5">
                                                                                    <MapPin className="w-3 h-3" />{v.pickup_city}
                                                                                </span>
                                                                            )}
                                                                        </div>
                                                                    </div>
                                                                    <Badge className={v.is_active ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700"}>
                                                                        {v.is_active ? 'Active' : 'Inactive'}
                                                                    </Badge>
                                                                </div>
                                                            ))}
                                                        </div>
                                                    )}
                                                </div>
                                            )}
                                        </div>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
