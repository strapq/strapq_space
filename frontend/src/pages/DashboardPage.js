import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { 
    Package, 
    Truck, 
    TrendingUp, 
    Clock, 
    CheckCircle2,
    AlertCircle,
    ArrowRight,
    Zap,
    Warehouse,
    DollarSign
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

export default function DashboardPage() {
    const { user, isMerchant } = useAuth();
    const [stats, setStats] = useState(null);
    const [prompts, setPrompts] = useState([]);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        fetchData();
    }, [isMerchant]);

    const fetchData = async () => {
        try {
            const [statsRes, promptsRes] = await Promise.all([
                axios.get(`${API}/dashboard/stats`),
                axios.get(`${API}/prompts`).catch(() => ({ data: { prompts: [] } }))
            ]);
            setStats(statsRes.data);
            setPrompts(promptsRes.data.prompts || []);
        } catch (error) {
            console.error('Error fetching dashboard data:', error);
            toast.error('Failed to load dashboard data');
        } finally {
            setLoading(false);
        }
    };

    if (loading) {
        return (
            <DashboardLayout>
                <div className="animate-pulse space-y-6">
                    <div className="h-8 bg-muted rounded w-48" />
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                        {[1, 2, 3, 4].map(i => (
                            <div key={i} className="h-32 bg-muted rounded-sm" />
                        ))}
                    </div>
                </div>
            </DashboardLayout>
        );
    }

    return (
        <DashboardLayout>
            <div className="space-y-8">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="dashboard-title">
                            {isMerchant ? 'Merchant Dashboard' : 'Provider Dashboard'}
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            Welcome back, {user?.full_name}
                        </p>
                    </div>
                    {isMerchant ? (
                        <Link to="/orders/new">
                            <Button className="rounded-sm" data-testid="new-order-btn">
                                <Package className="w-4 h-4 mr-2" />
                                New Order
                            </Button>
                        </Link>
                    ) : (
                        <Link to="/assets">
                            <Button className="rounded-sm bg-emerald-600 hover:bg-emerald-700" data-testid="add-asset-btn">
                                <Truck className="w-4 h-4 mr-2" />
                                Add Asset
                            </Button>
                        </Link>
                    )}
                </div>

                {/* Smart Prompts */}
                {prompts.length > 0 && (
                    <div className="space-y-3">
                        {prompts.slice(0, 2).map((prompt) => (
                            <div 
                                key={prompt.id}
                                className={`smart-prompt ${isMerchant ? 'merchant' : 'provider'} bg-card border rounded-sm p-4 flex items-center gap-4`}
                                data-testid="smart-prompt"
                            >
                                <div className={`w-10 h-10 rounded-sm flex items-center justify-center ${isMerchant ? 'bg-blue-100' : 'bg-emerald-100'}`}>
                                    <Zap className={`w-5 h-5 ${isMerchant ? 'text-blue-600' : 'text-emerald-600'}`} />
                                </div>
                                <div className="flex-1">
                                    <p className="font-medium">{prompt.message}</p>
                                </div>
                                <Button variant="ghost" size="sm" className="rounded-sm">
                                    <ArrowRight className="w-4 h-4" />
                                </Button>
                            </div>
                        ))}
                    </div>
                )}

                {/* Stats Grid */}
                {isMerchant ? (
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                        <Card className="rounded-sm stat-card" data-testid="stat-total-orders">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">Total Orders</CardTitle>
                                <Package className="w-5 h-5 text-muted-foreground" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-3xl">{stats?.total_orders || 0}</div>
                            </CardContent>
                        </Card>

                        <Card className="rounded-sm stat-card" data-testid="stat-pending">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">Pending</CardTitle>
                                <Clock className="w-5 h-5 text-amber-500" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-3xl">{stats?.pending_orders || 0}</div>
                            </CardContent>
                        </Card>

                        <Card className="rounded-sm stat-card" data-testid="stat-in-transit">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">In Transit</CardTitle>
                                <Truck className="w-5 h-5 text-blue-500" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-3xl">{stats?.in_transit || 0}</div>
                            </CardContent>
                        </Card>

                        <Card className="rounded-sm stat-card" data-testid="stat-spent">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">Total Spent</CardTitle>
                                <TrendingUp className="w-5 h-5 text-emerald-500" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-2xl">{formatNaira(stats?.total_spent || 0)}</div>
                            </CardContent>
                        </Card>
                    </div>
                ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                        <Card className="rounded-sm stat-card" data-testid="stat-total-assets">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">Total Assets</CardTitle>
                                <Warehouse className="w-5 h-5 text-muted-foreground" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-3xl">{stats?.total_assets || 0}</div>
                            </CardContent>
                        </Card>

                        <Card className="rounded-sm stat-card" data-testid="stat-active-assets">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">Active Assets</CardTitle>
                                <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-3xl">{stats?.active_assets || 0}</div>
                            </CardContent>
                        </Card>

                        <Card className="rounded-sm stat-card" data-testid="stat-completed-jobs">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">Completed Jobs</CardTitle>
                                <Package className="w-5 h-5 text-blue-500" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-3xl">{stats?.completed_jobs || 0}</div>
                            </CardContent>
                        </Card>

                        <Card className="rounded-sm stat-card" data-testid="stat-earnings">
                            <CardHeader className="flex flex-row items-center justify-between pb-2">
                                <CardTitle className="text-sm font-medium text-muted-foreground">Total Earnings</CardTitle>
                                <DollarSign className="w-5 h-5 text-emerald-500" />
                            </CardHeader>
                            <CardContent>
                                <div className="font-heading font-bold text-2xl">{formatNaira(stats?.total_earnings || 0)}</div>
                            </CardContent>
                        </Card>
                    </div>
                )}

                {/* Quick Actions */}
                <div className="grid md:grid-cols-2 gap-6">
                    {isMerchant ? (
                        <>
                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="flex items-center gap-2">
                                        <Truck className="w-5 h-5" />
                                        Find Transport
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    <p className="text-muted-foreground mb-4">
                                        Search for available trucks, bikes, and drones near your location.
                                    </p>
                                    <Link to="/orders/new">
                                        <Button variant="outline" className="rounded-sm" data-testid="find-transport-btn">
                                            Search Now <ArrowRight className="w-4 h-4 ml-2" />
                                        </Button>
                                    </Link>
                                </CardContent>
                            </Card>

                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="flex items-center gap-2">
                                        <Warehouse className="w-5 h-5" />
                                        Book Storage
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    <p className="text-muted-foreground mb-4">
                                        Find warehouses, cold storage, and dark stores for your inventory.
                                    </p>
                                    <Link to="/orders/new">
                                        <Button variant="outline" className="rounded-sm" data-testid="book-storage-btn">
                                            Find Storage <ArrowRight className="w-4 h-4 ml-2" />
                                        </Button>
                                    </Link>
                                </CardContent>
                            </Card>
                        </>
                    ) : (
                        <>
                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="flex items-center gap-2">
                                        <Truck className="w-5 h-5" />
                                        List New Asset
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    <p className="text-muted-foreground mb-4">
                                        Add your trucks, warehouses, or bikes to start earning.
                                    </p>
                                    <Link to="/assets">
                                        <Button variant="outline" className="rounded-sm bg-emerald-50 border-emerald-200 text-emerald-700 hover:bg-emerald-100" data-testid="list-asset-btn">
                                            Add Asset <ArrowRight className="w-4 h-4 ml-2" />
                                        </Button>
                                    </Link>
                                </CardContent>
                            </Card>

                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="flex items-center gap-2">
                                        <TrendingUp className="w-5 h-5" />
                                        Become Trusted Partner
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    <p className="text-muted-foreground mb-4">
                                        Get priority bookings and earn 20% more with Trusted Partner status.
                                    </p>
                                    <Badge variant="outline" className="badge-gold">
                                        {user?.trust_tier?.toUpperCase() || 'BRONZE'} Tier
                                    </Badge>
                                </CardContent>
                            </Card>
                        </>
                    )}
                </div>
            </div>
        </DashboardLayout>
    );
}
