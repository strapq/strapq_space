import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { 
    LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, 
    Tooltip, ResponsiveContainer, PieChart, Pie, Cell
} from 'recharts';
import { 
    Package, 
    Truck, 
    TrendingUp, 
    Clock, 
    CheckCircle2,
    ArrowRight,
    Zap,
    Warehouse,
    DollarSign,
    Star,
    BarChart3,
    Activity,
    MapPin,
    Percent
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

const COLORS = ['#0952b5', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6'];

export default function DashboardPage() {
    const { user, isMerchant } = useAuth();
    const [stats, setStats] = useState(null);
    const [analytics, setAnalytics] = useState(null);
    const [trends, setTrends] = useState([]);
    const [topRoutes, setTopRoutes] = useState([]);
    const [prompts, setPrompts] = useState([]);
    const [loading, setLoading] = useState(true);
    const [activeTab, setActiveTab] = useState('overview');

    useEffect(() => {
        fetchData();
    }, [isMerchant]);

    const fetchData = async () => {
        try {
            const [statsRes, promptsRes, analyticsRes, trendsRes, routesRes] = await Promise.all([
                axios.get(`${API}/dashboard/stats`),
                axios.get(`${API}/prompts`).catch(() => ({ data: { prompts: [] } })),
                axios.get(`${API}/analytics/overview`).catch(() => ({ data: null })),
                axios.get(`${API}/analytics/trends?days=30`).catch(() => ({ data: { trends: [] } })),
                axios.get(`${API}/analytics/top-routes`).catch(() => ({ data: { top_routes: [] } }))
            ]);
            setStats(statsRes.data);
            setPrompts(promptsRes.data.prompts || []);
            setAnalytics(analyticsRes.data);
            setTrends(trendsRes.data.trends || []);
            setTopRoutes(routesRes.data.top_routes || []);
        } catch (error) {
            console.error('Error fetching dashboard data:', error);
            toast.error('Failed to load dashboard data');
        } finally {
            setLoading(false);
        }
    };

    // Prepare chart data
    const last7DaysTrends = trends.slice(-7);
    const statusData = analytics?.status_breakdown ? 
        Object.entries(analytics.status_breakdown)
            .filter(([_, value]) => value > 0)
            .map(([key, value]) => ({ name: key, value })) 
        : [];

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
                <div className="space-y-3">
                    {prompts.length > 0 ? prompts.slice(0, 2).map((prompt) => (
                        <Link 
                            key={prompt.id}
                            to={prompt.action || '/dashboard'}
                            className={`smart-prompt ${isMerchant ? 'merchant' : 'provider'} bg-card border rounded-sm p-4 flex items-center gap-4 no-underline text-foreground hover:border-primary/40 transition-colors`}
                            data-testid="smart-prompt"
                        >
                            <div className={`w-10 h-10 rounded-sm flex items-center justify-center ${isMerchant ? 'bg-blue-100' : 'bg-emerald-100'}`}>
                                <Zap className={`w-5 h-5 ${isMerchant ? 'text-blue-600' : 'text-emerald-600'}`} />
                            </div>
                            <div className="flex-1">
                                <p className="font-medium">{prompt.text}</p>
                            </div>
                            <ArrowRight className="w-4 h-4 text-muted-foreground" />
                        </Link>
                    )) : (
                        <div className={`bg-card border rounded-sm p-4 flex items-center gap-4`}>
                            <div className={`w-10 h-10 rounded-sm flex items-center justify-center ${isMerchant ? 'bg-blue-100' : 'bg-emerald-100'}`}>
                                <Zap className={`w-5 h-5 ${isMerchant ? 'text-blue-600' : 'text-emerald-600'}`} />
                            </div>
                            <div className="flex-1">
                                <p className="font-medium">
                                    {isMerchant 
                                        ? 'Ready to move goods? Create your first delivery order to get matched with providers.'
                                        : 'List your assets to start receiving delivery requests from merchants.'
                                    }
                                </p>
                            </div>
                            <Link to={isMerchant ? '/orders/new' : '/assets'}>
                                <Button variant="ghost" size="sm" className="rounded-sm">
                                    <ArrowRight className="w-4 h-4" />
                                </Button>
                            </Link>
                        </div>
                    )}
                </div>

                {/* Dashboard Tabs */}
                <Tabs value={activeTab} onValueChange={setActiveTab}>
                    <TabsList className="rounded-sm">
                        <TabsTrigger value="overview" className="rounded-sm" data-testid="tab-overview">
                            <Activity className="w-4 h-4 mr-2" />
                            Overview
                        </TabsTrigger>
                        <TabsTrigger value="analytics" className="rounded-sm" data-testid="tab-analytics">
                            <BarChart3 className="w-4 h-4 mr-2" />
                            Analytics
                        </TabsTrigger>
                    </TabsList>

                    {/* Overview Tab */}
                    <TabsContent value="overview" className="mt-6 space-y-8">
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
                                        {analytics?.orders_this_month > 0 && (
                                            <p className="text-xs text-muted-foreground mt-1">
                                                +{analytics.orders_this_month} this month
                                            </p>
                                        )}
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
                                                Make Delivery
                                            </CardTitle>
                                        </CardHeader>
                                        <CardContent>
                                            <p className="text-muted-foreground mb-4">
                                                Create a new delivery order and get matched with available logistics partners.
                                            </p>
                                            <Link to="/orders/new">
                                                <Button variant="outline" className="rounded-sm" data-testid="find-transport-btn">
                                                    New Delivery <ArrowRight className="w-4 h-4 ml-2" />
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
                    </TabsContent>

                    {/* Analytics Tab */}
                    <TabsContent value="analytics" className="mt-6 space-y-6">
                        {/* Analytics Stats Row */}
                        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                            <Card className="rounded-sm">
                                <CardContent className="p-4">
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-blue-100 flex items-center justify-center">
                                            <CheckCircle2 className="w-5 h-5 text-blue-600" />
                                        </div>
                                        <div>
                                            <p className="text-xs text-muted-foreground">Completed</p>
                                            <p className="font-heading font-bold text-xl">{analytics?.completed_orders || 0}</p>
                                        </div>
                                    </div>
                                </CardContent>
                            </Card>
                            
                            <Card className="rounded-sm">
                                <CardContent className="p-4">
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-emerald-100 flex items-center justify-center">
                                            <DollarSign className="w-5 h-5 text-emerald-600" />
                                        </div>
                                        <div>
                                            <p className="text-xs text-muted-foreground">This Month</p>
                                            <p className="font-heading font-bold text-lg">{formatNaira(analytics?.revenue_this_month || 0)}</p>
                                        </div>
                                    </div>
                                </CardContent>
                            </Card>
                            
                            <Card className="rounded-sm">
                                <CardContent className="p-4">
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-amber-100 flex items-center justify-center">
                                            <Star className="w-5 h-5 text-amber-600" />
                                        </div>
                                        <div>
                                            <p className="text-xs text-muted-foreground">Avg Rating</p>
                                            <p className="font-heading font-bold text-xl">
                                                {analytics?.average_rating ? `${analytics.average_rating}/5` : 'N/A'}
                                            </p>
                                        </div>
                                    </div>
                                </CardContent>
                            </Card>
                            
                            <Card className="rounded-sm">
                                <CardContent className="p-4">
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-sm bg-purple-100 flex items-center justify-center">
                                            <Percent className="w-5 h-5 text-purple-600" />
                                        </div>
                                        <div>
                                            <p className="text-xs text-muted-foreground">Success Rate</p>
                                            <p className="font-heading font-bold text-xl">{analytics?.success_rate || 0}%</p>
                                        </div>
                                    </div>
                                </CardContent>
                            </Card>
                        </div>

                        {/* Charts Row */}
                        <div className="grid lg:grid-cols-2 gap-6">
                            {/* Orders Trend Chart */}
                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="text-base flex items-center gap-2">
                                        <Activity className="w-4 h-4" />
                                        Orders (Last 7 Days)
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    {last7DaysTrends.length > 0 ? (
                                        <ResponsiveContainer width="100%" height={200}>
                                            <BarChart data={last7DaysTrends}>
                                                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                                                <XAxis 
                                                    dataKey="date" 
                                                    tickFormatter={(val) => new Date(val).toLocaleDateString('en-NG', { weekday: 'short' })}
                                                    fontSize={12}
                                                />
                                                <YAxis fontSize={12} />
                                                <Tooltip 
                                                    formatter={(value) => [value, 'Orders']}
                                                    labelFormatter={(label) => new Date(label).toLocaleDateString('en-NG', { dateStyle: 'medium' })}
                                                />
                                                <Bar dataKey="orders" fill="#0952b5" radius={[4, 4, 0, 0]} />
                                            </BarChart>
                                        </ResponsiveContainer>
                                    ) : (
                                        <div className="h-[200px] flex items-center justify-center text-muted-foreground">
                                            No data available
                                        </div>
                                    )}
                                </CardContent>
                            </Card>

                            {/* Revenue Trend Chart */}
                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="text-base flex items-center gap-2">
                                        <TrendingUp className="w-4 h-4" />
                                        Revenue (Last 7 Days)
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    {last7DaysTrends.length > 0 ? (
                                        <ResponsiveContainer width="100%" height={200}>
                                            <LineChart data={last7DaysTrends}>
                                                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                                                <XAxis 
                                                    dataKey="date" 
                                                    tickFormatter={(val) => new Date(val).toLocaleDateString('en-NG', { weekday: 'short' })}
                                                    fontSize={12}
                                                />
                                                <YAxis 
                                                    fontSize={12}
                                                    tickFormatter={(val) => `₦${(val/1000).toFixed(0)}k`}
                                                />
                                                <Tooltip 
                                                    formatter={(value) => [formatNaira(value), 'Revenue']}
                                                    labelFormatter={(label) => new Date(label).toLocaleDateString('en-NG', { dateStyle: 'medium' })}
                                                />
                                                <Line 
                                                    type="monotone" 
                                                    dataKey="revenue" 
                                                    stroke="#10b981" 
                                                    strokeWidth={2}
                                                    dot={{ fill: '#10b981', strokeWidth: 2 }}
                                                />
                                            </LineChart>
                                        </ResponsiveContainer>
                                    ) : (
                                        <div className="h-[200px] flex items-center justify-center text-muted-foreground">
                                            No data available
                                        </div>
                                    )}
                                </CardContent>
                            </Card>
                        </div>

                        {/* Bottom Row */}
                        <div className="grid lg:grid-cols-2 gap-6">
                            {/* Order Status Breakdown */}
                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="text-base flex items-center gap-2">
                                        <BarChart3 className="w-4 h-4" />
                                        Order Status Breakdown
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    {statusData.length > 0 ? (
                                        <div className="flex items-center gap-6">
                                            <ResponsiveContainer width={150} height={150}>
                                                <PieChart>
                                                    <Pie
                                                        data={statusData}
                                                        cx="50%"
                                                        cy="50%"
                                                        innerRadius={40}
                                                        outerRadius={60}
                                                        dataKey="value"
                                                    >
                                                        {statusData.map((entry, index) => (
                                                            <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                                                        ))}
                                                    </Pie>
                                                    <Tooltip />
                                                </PieChart>
                                            </ResponsiveContainer>
                                            <div className="space-y-2">
                                                {statusData.map((item, index) => (
                                                    <div key={item.name} className="flex items-center gap-2">
                                                        <div 
                                                            className="w-3 h-3 rounded-full" 
                                                            style={{ backgroundColor: COLORS[index % COLORS.length] }}
                                                        />
                                                        <span className="text-sm capitalize">{item.name}</span>
                                                        <span className="text-sm font-medium ml-auto">{item.value}</span>
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    ) : (
                                        <div className="h-[150px] flex items-center justify-center text-muted-foreground">
                                            No data available
                                        </div>
                                    )}
                                </CardContent>
                            </Card>

                            {/* Top Routes */}
                            <Card className="rounded-sm">
                                <CardHeader>
                                    <CardTitle className="text-base flex items-center gap-2">
                                        <MapPin className="w-4 h-4" />
                                        Top Routes
                                    </CardTitle>
                                </CardHeader>
                                <CardContent>
                                    {topRoutes.length > 0 ? (
                                        <div className="space-y-3">
                                            {topRoutes.slice(0, 5).map((route, index) => (
                                                <div key={route.route} className="flex items-center justify-between">
                                                    <div className="flex items-center gap-2">
                                                        <span className="w-5 h-5 rounded-full bg-primary/10 flex items-center justify-center text-xs font-medium">
                                                            {index + 1}
                                                        </span>
                                                        <span className="text-sm truncate max-w-[180px]">{route.route}</span>
                                                    </div>
                                                    <div className="text-right">
                                                        <p className="text-sm font-medium">{route.count} orders</p>
                                                        <p className="text-xs text-muted-foreground">{formatNaira(route.revenue)}</p>
                                                    </div>
                                                </div>
                                            ))}
                                        </div>
                                    ) : (
                                        <div className="h-[150px] flex items-center justify-center text-muted-foreground">
                                            No route data available
                                        </div>
                                    )}
                                </CardContent>
                            </Card>
                        </div>
                    </TabsContent>
                </Tabs>
            </div>
        </DashboardLayout>
    );
}
