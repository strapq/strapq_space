import { useState, useEffect } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { PartnerAdvisor } from '@/components/PartnerAdvisor';
import { 
    Truck, 
    Building2,
    MapPin,
    Star,
    CheckCircle2,
    Clock,
    XCircle,
    Loader2,
    GripVertical,
    ArrowUpDown,
    DollarSign,
    Wallet,
    Users,
    Search,
    Filter,
    Plus,
    Settings,
    AlertCircle,
    Link2,
    Unlink,
    Sparkles
} from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const formatNaira = (amount) => {
    return new Intl.NumberFormat('en-NG', {
        style: 'currency',
        currency: 'NGN',
        minimumFractionDigits: 0
    }).format(amount);
};

export default function CarrierRosterPage() {
    const { user } = useAuth();
    const [activeTab, setActiveTab] = useState('roster');
    const [partners, setPartners] = useState([]);
    const [connections, setConnections] = useState([]);
    const [apiKeys, setApiKeys] = useState([]);
    const [loading, setLoading] = useState(true);
    const [searchQuery, setSearchQuery] = useState('');
    const [cityFilter, setCityFilter] = useState('');
    const [connectDialogOpen, setConnectDialogOpen] = useState(false);
    const [selectedPartner, setSelectedPartner] = useState(null);
    const [settingsDialogOpen, setSettingsDialogOpen] = useState(false);
    const [selectedApiKey, setSelectedApiKey] = useState(null);
    const [submitting, setSubmitting] = useState(false);
    const [advisorOpen, setAdvisorOpen] = useState(false);

    useEffect(() => {
        fetchData();
    }, []);

    const fetchData = async () => {
        try {
            const [partnersRes, connectionsRes, apiKeysRes] = await Promise.all([
                axios.get(`${API}/logistics-partners`),
                axios.get(`${API}/carrier-roster`).catch(() => ({ data: [] })),
                axios.get(`${API}/api-keys`)
            ]);
            setPartners(partnersRes.data);
            setConnections(connectionsRes.data || []);
            setApiKeys(apiKeysRes.data);
        } catch (error) {
            console.error('Error fetching data:', error);
            toast.error('Failed to load carrier data');
        } finally {
            setLoading(false);
        }
    };

    const handleConnect = async (partnerId) => {
        setSubmitting(true);
        try {
            await axios.post(`${API}/logistics-partners/${partnerId}/connect`);
            toast.success('Connection request sent!');
            setConnectDialogOpen(false);
            fetchData();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to send connection request');
        } finally {
            setSubmitting(false);
        }
    };

    const handleDisconnect = async (connectionId) => {
        if (!window.confirm('Are you sure you want to disconnect from this partner?')) return;
        
        try {
            await axios.delete(`${API}/carrier-roster/${connectionId}`);
            toast.success('Disconnected from partner');
            fetchData();
        } catch (error) {
            toast.error('Failed to disconnect');
        }
    };

    const handleUpdatePriority = async (connectionId, direction) => {
        try {
            await axios.put(`${API}/carrier-roster/${connectionId}/priority`, { direction });
            fetchData();
        } catch (error) {
            toast.error('Failed to update priority');
        }
    };

    const handleUpdateApiKeySettings = async (settings) => {
        setSubmitting(true);
        try {
            await axios.put(`${API}/api-keys/${selectedApiKey.id}/settings`, settings);
            toast.success('Routing settings updated!');
            setSettingsDialogOpen(false);
            fetchData();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to update settings');
        } finally {
            setSubmitting(false);
        }
    };

    // Filter partners
    const filteredPartners = partners.filter(p => {
        const matchesSearch = !searchQuery || 
            p.business_name.toLowerCase().includes(searchQuery.toLowerCase()) ||
            p.description?.toLowerCase().includes(searchQuery.toLowerCase());
        
        const matchesCity = !cityFilter || 
            p.coverage_zones?.some(zone => 
                zone.origin_cities?.includes(cityFilter) || 
                zone.destination_cities?.includes(cityFilter)
            );
        
        return matchesSearch && matchesCity;
    });

    // Get all unique cities from coverage zones
    const allCities = [...new Set(
        partners.flatMap(p => 
            (p.coverage_zones || []).flatMap(z => [...(z.origin_cities || []), ...(z.destination_cities || [])])
        )
    )].sort();

    // Get connected partner IDs
    const connectedPartnerIds = connections.map(c => c.partner_id);

    if (loading) {
        return (
            <DashboardLayout>
                <div className="animate-pulse space-y-6">
                    <div className="h-8 bg-muted rounded w-48" />
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                        {[1, 2, 3].map(i => (
                            <div key={i} className="h-48 bg-muted rounded-sm" />
                        ))}
                    </div>
                </div>
            </DashboardLayout>
        );
    }

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="carrier-roster-title">
                            Logistics Partners
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            Connect with logistics partners for automated order routing
                        </p>
                    </div>
                    <div className="flex items-center gap-2">
                        <Button onClick={() => setAdvisorOpen(true)} data-testid="open-partner-advisor"
                            className="bg-gradient-to-r from-violet-600 to-[#0952b5] hover:opacity-95">
                            <Sparkles className="w-4 h-4 mr-2" /> Partner Advisor
                        </Button>
                        <Badge variant="outline" className="px-3 py-1">
                            <Users className="w-3 h-3 mr-1" />
                            {connections.filter(c => c.status === 'approved').length} Active Partners
                        </Badge>
                    </div>
                </div>
                <PartnerAdvisor open={advisorOpen} onOpenChange={setAdvisorOpen} onConnected={fetchData} />

                {/* Wallet Balance Card */}
                <Card className="rounded-sm bg-gradient-to-r from-[#0952b5] to-blue-700 text-white">
                    <CardContent className="p-6">
                        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                            <div className="flex items-center gap-4">
                                <div className="w-12 h-12 bg-white/20 rounded-sm flex items-center justify-center">
                                    <Wallet className="w-6 h-6" />
                                </div>
                                <div>
                                    <p className="text-white/80 text-sm">Business Wallet</p>
                                    <p className="font-heading font-bold text-2xl">
                                        {formatNaira(user?.wallet_balance || 0)}
                                    </p>
                                </div>
                            </div>
                            <div className="flex items-center gap-3">
                                <Button variant="secondary" className="rounded-sm" asChild>
                                    <a href="/wallet">
                                        <Plus className="w-4 h-4 mr-2" />
                                        Top Up Wallet
                                    </a>
                                </Button>
                            </div>
                        </div>
                        <p className="text-white/70 text-sm mt-4">
                            Use your wallet to absorb delivery fees for customers when using &quot;Business bears cost&quot; routing
                        </p>
                    </CardContent>
                </Card>

                {/* Tabs */}
                <Tabs value={activeTab} onValueChange={setActiveTab}>
                    <TabsList className="rounded-sm">
                        <TabsTrigger value="roster" className="rounded-sm" data-testid="tab-roster">
                            <Link2 className="w-4 h-4 mr-2" />
                            My Roster
                        </TabsTrigger>
                        <TabsTrigger value="discover" className="rounded-sm" data-testid="tab-discover">
                            <Search className="w-4 h-4 mr-2" />
                            Discover Partners
                        </TabsTrigger>
                        <TabsTrigger value="settings" className="rounded-sm" data-testid="tab-settings">
                            <Settings className="w-4 h-4 mr-2" />
                            Routing Settings
                        </TabsTrigger>
                    </TabsList>

                    {/* My Roster Tab */}
                    <TabsContent value="roster" className="space-y-6 mt-6">
                        {connections.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="flex flex-col items-center justify-center py-12">
                                    <Truck className="w-12 h-12 text-muted-foreground mb-4" />
                                    <h3 className="font-heading font-bold text-lg mb-2">No Partners Yet</h3>
                                    <p className="text-muted-foreground text-center mb-4">
                                        Connect with logistics partners to enable automated order routing
                                    </p>
                                    <Button 
                                        className="rounded-sm"
                                        onClick={() => setActiveTab('discover')}
                                    >
                                        <Search className="w-4 h-4 mr-2" />
                                        Discover Partners
                                    </Button>
                                </CardContent>
                            </Card>
                        ) : (
                            <div className="space-y-4">
                                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                                    <GripVertical className="w-4 h-4" />
                                    <span>Drag to reorder priority (used in &quot;Preferred Sequence&quot; routing)</span>
                                </div>

                                {connections.map((connection, index) => (
                                    <Card 
                                        key={connection.id} 
                                        className="rounded-sm"
                                        data-testid="roster-partner-card"
                                    >
                                        <CardContent className="p-4">
                                            <div className="flex items-center gap-4">
                                                <div className="flex flex-col items-center gap-1">
                                                    <Button 
                                                        variant="ghost" 
                                                        size="icon"
                                                        className="h-6 w-6"
                                                        onClick={() => handleUpdatePriority(connection.id, 'up')}
                                                        disabled={index === 0}
                                                    >
                                                        <ArrowUpDown className="w-3 h-3 rotate-180" />
                                                    </Button>
                                                    <span className="text-xs font-medium text-muted-foreground">
                                                        #{connection.priority_order + 1}
                                                    </span>
                                                    <Button 
                                                        variant="ghost" 
                                                        size="icon"
                                                        className="h-6 w-6"
                                                        onClick={() => handleUpdatePriority(connection.id, 'down')}
                                                        disabled={index === connections.length - 1}
                                                    >
                                                        <ArrowUpDown className="w-3 h-3" />
                                                    </Button>
                                                </div>

                                                <div className="w-12 h-12 bg-primary/10 rounded-sm flex items-center justify-center flex-shrink-0">
                                                    <Building2 className="w-6 h-6 text-primary" />
                                                </div>

                                                <div className="flex-1 min-w-0">
                                                    <div className="flex items-center gap-2">
                                                        <h3 className="font-medium truncate">{connection.partner_name}</h3>
                                                        {connection.partner_is_verified && (
                                                            <Badge variant="secondary" className="text-xs">
                                                                <CheckCircle2 className="w-3 h-3 mr-1" />
                                                                Verified
                                                            </Badge>
                                                        )}
                                                    </div>
                                                    <div className="flex items-center gap-4 mt-1 text-sm text-muted-foreground">
                                                        <span className="flex items-center gap-1">
                                                            <Star className="w-3 h-3 fill-amber-400 text-amber-400" />
                                                            {connection.partner_rating?.toFixed(1) || 'N/A'}
                                                        </span>
                                                        <span>{connection.partner_completed_jobs || 0} jobs</span>
                                                        <Badge variant="outline" className="text-xs capitalize">
                                                            {connection.partner_pricing_model}
                                                        </Badge>
                                                    </div>
                                                </div>

                                                <div className="flex items-center gap-2">
                                                    <Badge 
                                                        variant={connection.status === 'approved' ? 'default' : 'secondary'}
                                                        className={connection.status === 'pending' ? 'bg-amber-100 text-amber-800' : ''}
                                                    >
                                                        {connection.status === 'approved' && <CheckCircle2 className="w-3 h-3 mr-1" />}
                                                        {connection.status === 'pending' && <Clock className="w-3 h-3 mr-1" />}
                                                        {connection.status === 'rejected' && <XCircle className="w-3 h-3 mr-1" />}
                                                        {connection.status}
                                                    </Badge>
                                                    <Button 
                                                        variant="ghost" 
                                                        size="sm"
                                                        className="text-red-600 hover:text-red-700 hover:bg-red-50"
                                                        onClick={() => handleDisconnect(connection.id)}
                                                    >
                                                        <Unlink className="w-4 h-4" />
                                                    </Button>
                                                </div>
                                            </div>

                                            {/* Coverage Zones */}
                                            {connection.coverage_zones && connection.coverage_zones.length > 0 && (
                                                <div className="mt-4 pt-4 border-t">
                                                    <p className="text-xs text-muted-foreground mb-2">Coverage Zones:</p>
                                                    <div className="flex flex-wrap gap-2">
                                                        {connection.coverage_zones.slice(0, 3).map((zone, i) => (
                                                            <Badge key={i} variant="outline" className="text-xs">
                                                                <MapPin className="w-3 h-3 mr-1" />
                                                                {zone.origin_cities?.[0]} → {zone.destination_cities?.[0]}
                                                            </Badge>
                                                        ))}
                                                        {connection.coverage_zones.length > 3 && (
                                                            <Badge variant="outline" className="text-xs">
                                                                +{connection.coverage_zones.length - 3} more
                                                            </Badge>
                                                        )}
                                                    </div>
                                                </div>
                                            )}
                                        </CardContent>
                                    </Card>
                                ))}
                            </div>
                        )}
                    </TabsContent>

                    {/* Discover Partners Tab */}
                    <TabsContent value="discover" className="space-y-6 mt-6">
                        {/* Search & Filter */}
                        <div className="flex flex-col sm:flex-row gap-4">
                            <div className="relative flex-1">
                                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                                <Input
                                    placeholder="Search partners..."
                                    value={searchQuery}
                                    onChange={(e) => setSearchQuery(e.target.value)}
                                    className="pl-10 rounded-sm"
                                    data-testid="partner-search-input"
                                />
                            </div>
                            <Select value={cityFilter} onValueChange={setCityFilter}>
                                <SelectTrigger className="w-full sm:w-48 rounded-sm">
                                    <Filter className="w-4 h-4 mr-2" />
                                    <SelectValue placeholder="Filter by city" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem value="">All Cities</SelectItem>
                                    {allCities.map(city => (
                                        <SelectItem key={city} value={city}>{city}</SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>

                        {/* Partners Grid */}
                        {filteredPartners.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="flex flex-col items-center justify-center py-12">
                                    <Building2 className="w-12 h-12 text-muted-foreground mb-4" />
                                    <h3 className="font-heading font-bold text-lg mb-2">No Partners Found</h3>
                                    <p className="text-muted-foreground text-center">
                                        {searchQuery || cityFilter 
                                            ? 'Try adjusting your search or filter'
                                            : 'No logistics partners are currently available'}
                                    </p>
                                </CardContent>
                            </Card>
                        ) : (
                            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                                {filteredPartners.map((partner) => {
                                    const isConnected = connectedPartnerIds.includes(partner.id);
                                    return (
                                        <Card 
                                            key={partner.id} 
                                            className="rounded-sm hover:shadow-md transition-shadow"
                                            data-testid="discover-partner-card"
                                        >
                                            <CardHeader className="pb-3">
                                                <div className="flex items-start justify-between">
                                                    <div className="flex items-center gap-3">
                                                        <div className="w-10 h-10 bg-primary/10 rounded-sm flex items-center justify-center">
                                                            <Building2 className="w-5 h-5 text-primary" />
                                                        </div>
                                                        <div>
                                                            <CardTitle className="text-base">{partner.business_name}</CardTitle>
                                                            <div className="flex items-center gap-2 mt-0.5">
                                                                <span className="flex items-center text-xs text-muted-foreground">
                                                                    <Star className="w-3 h-3 fill-amber-400 text-amber-400 mr-1" />
                                                                    {partner.rating?.toFixed(1) || 'N/A'}
                                                                </span>
                                                                {partner.is_verified && (
                                                                    <Badge variant="secondary" className="text-xs h-5">
                                                                        Verified
                                                                    </Badge>
                                                                )}
                                                            </div>
                                                        </div>
                                                    </div>
                                                </div>
                                            </CardHeader>
                                            <CardContent className="space-y-4">
                                                {partner.description && (
                                                    <p className="text-sm text-muted-foreground line-clamp-2">
                                                        {partner.description}
                                                    </p>
                                                )}

                                                <div className="flex items-center justify-between text-sm">
                                                    <span className="text-muted-foreground">Pricing Model</span>
                                                    <Badge variant="outline" className="capitalize">
                                                        <DollarSign className="w-3 h-3 mr-1" />
                                                        {partner.pricing_model}
                                                    </Badge>
                                                </div>

                                                <div className="flex items-center justify-between text-sm">
                                                    <span className="text-muted-foreground">Completed Jobs</span>
                                                    <span className="font-medium">{partner.completed_jobs || 0}</span>
                                                </div>

                                                {/* Coverage preview */}
                                                {partner.coverage_zones && partner.coverage_zones.length > 0 && (
                                                    <div className="pt-3 border-t">
                                                        <p className="text-xs text-muted-foreground mb-2">Coverage:</p>
                                                        <div className="flex flex-wrap gap-1">
                                                            {partner.coverage_zones.slice(0, 2).map((zone, i) => (
                                                                <Badge key={i} variant="outline" className="text-xs">
                                                                    {zone.origin_cities?.[0]} → {zone.destination_cities?.[0]}
                                                                </Badge>
                                                            ))}
                                                        </div>
                                                    </div>
                                                )}

                                                <Button 
                                                    className="w-full rounded-sm mt-2"
                                                    variant={isConnected ? 'secondary' : 'default'}
                                                    disabled={isConnected}
                                                    onClick={() => {
                                                        setSelectedPartner(partner);
                                                        setConnectDialogOpen(true);
                                                    }}
                                                    data-testid="connect-partner-btn"
                                                >
                                                    {isConnected ? (
                                                        <>
                                                            <CheckCircle2 className="w-4 h-4 mr-2" />
                                                            Connected
                                                        </>
                                                    ) : (
                                                        <>
                                                            <Link2 className="w-4 h-4 mr-2" />
                                                            Connect
                                                        </>
                                                    )}
                                                </Button>
                                            </CardContent>
                                        </Card>
                                    );
                                })}
                            </div>
                        )}
                    </TabsContent>

                    {/* Routing Settings Tab */}
                    <TabsContent value="settings" className="space-y-6 mt-6">
                        <Card className="rounded-sm bg-blue-50 border-blue-200">
                            <CardContent className="p-4">
                                <div className="flex gap-3">
                                    <AlertCircle className="w-5 h-5 text-blue-600 flex-shrink-0 mt-0.5" />
                                    <div>
                                        <h4 className="font-medium text-blue-900">Routing Settings</h4>
                                        <p className="text-sm text-blue-700 mt-1">
                                            Configure how orders from each API key are automatically routed to your carrier roster.
                                            These settings determine pricing priority and who pays for delivery.
                                        </p>
                                    </div>
                                </div>
                            </CardContent>
                        </Card>

                        {apiKeys.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="flex flex-col items-center justify-center py-12">
                                    <Settings className="w-12 h-12 text-muted-foreground mb-4" />
                                    <h3 className="font-heading font-bold text-lg mb-2">No API Keys</h3>
                                    <p className="text-muted-foreground text-center mb-4">
                                        Create an API key first to configure routing settings
                                    </p>
                                    <Button className="rounded-sm" asChild>
                                        <a href="/api-keys">
                                            <Plus className="w-4 h-4 mr-2" />
                                            Create API Key
                                        </a>
                                    </Button>
                                </CardContent>
                            </Card>
                        ) : (
                            <div className="space-y-4">
                                {apiKeys.map((apiKey) => (
                                    <Card key={apiKey.id} className="rounded-sm" data-testid="api-key-settings-card">
                                        <CardContent className="p-6">
                                            <div className="flex flex-col lg:flex-row lg:items-center gap-4">
                                                <div className="flex-1">
                                                    <div className="flex items-center gap-2">
                                                        <h3 className="font-medium">{apiKey.name}</h3>
                                                        <Badge variant="outline" className="text-xs capitalize">
                                                            {apiKey.platform}
                                                        </Badge>
                                                    </div>
                                                    <div className="flex flex-wrap gap-4 mt-3 text-sm">
                                                        <div className="flex items-center gap-2">
                                                            <span className="text-muted-foreground">Routing:</span>
                                                            <Badge variant={apiKey.routing_priority === 'cheapest_first' ? 'default' : 'secondary'}>
                                                                {apiKey.routing_priority === 'cheapest_first' ? 'Cheapest First' : 'Preferred Sequence'}
                                                            </Badge>
                                                        </div>
                                                        <div className="flex items-center gap-2">
                                                            <span className="text-muted-foreground">Cost Bearer:</span>
                                                            <Badge variant={apiKey.delivery_cost_bearer === 'business' ? 'default' : 'secondary'}>
                                                                {apiKey.delivery_cost_bearer === 'business' ? 'Business (Wallet)' : 'Customer'}
                                                            </Badge>
                                                        </div>
                                                    </div>
                                                </div>
                                                <Button 
                                                    variant="outline" 
                                                    className="rounded-sm"
                                                    onClick={() => {
                                                        setSelectedApiKey(apiKey);
                                                        setSettingsDialogOpen(true);
                                                    }}
                                                    data-testid="edit-routing-settings-btn"
                                                >
                                                    <Settings className="w-4 h-4 mr-2" />
                                                    Edit Settings
                                                </Button>
                                            </div>
                                        </CardContent>
                                    </Card>
                                ))}
                            </div>
                        )}
                    </TabsContent>
                </Tabs>
            </div>

            {/* Connect Partner Dialog */}
            <Dialog open={connectDialogOpen} onOpenChange={setConnectDialogOpen}>
                <DialogContent className="max-w-md">
                    <DialogHeader>
                        <DialogTitle className="font-heading">Connect to Partner</DialogTitle>
                        <DialogDescription>
                            Send a connection request to {selectedPartner?.business_name}
                        </DialogDescription>
                    </DialogHeader>
                    
                    {selectedPartner && (
                        <div className="space-y-4 py-4">
                            <div className="flex items-center gap-3 p-3 bg-secondary rounded-sm">
                                <Building2 className="w-8 h-8 text-primary" />
                                <div>
                                    <p className="font-medium">{selectedPartner.business_name}</p>
                                    <p className="text-sm text-muted-foreground">
                                        {selectedPartner.pricing_model === 'static' ? 'Zonal Flat Rate' : 'Dynamic Pricing'}
                                    </p>
                                </div>
                            </div>
                            
                            {selectedPartner.coverage_zones && selectedPartner.coverage_zones.length > 0 && (
                                <div>
                                    <Label className="text-xs text-muted-foreground">Coverage Zones</Label>
                                    <div className="flex flex-wrap gap-2 mt-2">
                                        {selectedPartner.coverage_zones.map((zone, i) => (
                                            <Badge key={i} variant="outline">
                                                {zone.origin_cities?.join(', ')} → {zone.destination_cities?.join(', ')}
                                            </Badge>
                                        ))}
                                    </div>
                                </div>
                            )}
                        </div>
                    )}

                    <DialogFooter>
                        <Button variant="outline" onClick={() => setConnectDialogOpen(false)}>
                            Cancel
                        </Button>
                        <Button 
                            onClick={() => handleConnect(selectedPartner?.id)}
                            disabled={submitting}
                            className="rounded-sm"
                            data-testid="confirm-connect-btn"
                        >
                            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Send Request'}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            {/* Routing Settings Dialog */}
            <Dialog open={settingsDialogOpen} onOpenChange={setSettingsDialogOpen}>
                <DialogContent className="max-w-md">
                    <DialogHeader>
                        <DialogTitle className="font-heading">Routing Settings</DialogTitle>
                        <DialogDescription>
                            Configure how orders from &quot;{selectedApiKey?.name}&quot; are routed
                        </DialogDescription>
                    </DialogHeader>
                    
                    {selectedApiKey && (
                        <RoutingSettingsForm 
                            apiKey={selectedApiKey}
                            onSubmit={handleUpdateApiKeySettings}
                            submitting={submitting}
                            walletBalance={user?.wallet_balance || 0}
                        />
                    )}
                </DialogContent>
            </Dialog>
        </DashboardLayout>
    );
}

// Separate form component for settings
function RoutingSettingsForm({ apiKey, onSubmit, submitting, walletBalance }) {
    const [routingPriority, setRoutingPriority] = useState(apiKey.routing_priority || 'cheapest_first');
    const [deliveryCostBearer, setDeliveryCostBearer] = useState(apiKey.delivery_cost_bearer || 'customer');

    const handleSubmit = (e) => {
        e.preventDefault();
        onSubmit({
            routing_priority: routingPriority,
            delivery_cost_bearer: deliveryCostBearer
        });
    };

    return (
        <form onSubmit={handleSubmit} className="space-y-6 py-4">
            {/* Routing Priority */}
            <div className="space-y-3">
                <Label>Routing Priority</Label>
                <p className="text-sm text-muted-foreground">
                    How should orders be assigned to partners?
                </p>
                <Select value={routingPriority} onValueChange={setRoutingPriority}>
                    <SelectTrigger className="rounded-sm">
                        <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                        <SelectItem value="cheapest_first">
                            <div className="flex items-center gap-2">
                                <DollarSign className="w-4 h-4" />
                                <span>Cheapest First</span>
                            </div>
                        </SelectItem>
                        <SelectItem value="preferred_sequence">
                            <div className="flex items-center gap-2">
                                <ArrowUpDown className="w-4 h-4" />
                                <span>Preferred Sequence</span>
                            </div>
                        </SelectItem>
                    </SelectContent>
                </Select>
                <p className="text-xs text-muted-foreground">
                    {routingPriority === 'cheapest_first' 
                        ? 'Orders go to the partner with the lowest price for that route'
                        : 'Orders go to partners in order of your roster priority'}
                </p>
            </div>

            {/* Cost Bearer */}
            <div className="space-y-3">
                <Label>Delivery Cost Bearer</Label>
                <p className="text-sm text-muted-foreground">
                    Who pays for the delivery fee?
                </p>
                <Select value={deliveryCostBearer} onValueChange={setDeliveryCostBearer}>
                    <SelectTrigger className="rounded-sm">
                        <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                        <SelectItem value="customer">
                            <div className="flex items-center gap-2">
                                <Users className="w-4 h-4" />
                                <span>Customer Pays</span>
                            </div>
                        </SelectItem>
                        <SelectItem value="business">
                            <div className="flex items-center gap-2">
                                <Wallet className="w-4 h-4" />
                                <span>Business Pays (Wallet)</span>
                            </div>
                        </SelectItem>
                    </SelectContent>
                </Select>
                {deliveryCostBearer === 'business' && (
                    <div className="p-3 bg-amber-50 border border-amber-200 rounded-sm">
                        <p className="text-xs text-amber-800">
                            <strong>Wallet Balance:</strong> {formatNaira(walletBalance)}<br/>
                            Delivery fees will be deducted from your wallet. Ensure sufficient balance.
                        </p>
                    </div>
                )}
            </div>

            <DialogFooter>
                <Button type="submit" disabled={submitting} className="rounded-sm">
                    {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Save Settings'}
                </Button>
            </DialogFooter>
        </form>
    );
}
