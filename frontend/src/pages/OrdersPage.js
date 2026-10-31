import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { RatingDialog } from '@/components/RatingDialog';
import { 
    Plus, 
    Package, 
    Truck,
    Search,
    ArrowRight,
    Clock,
    CheckCircle2,
    AlertCircle,
    MapPin,
    Star,
    PackageCheck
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

const statusConfig = {
    pending: { icon: Clock, color: 'bg-amber-50 text-amber-700 border-amber-200', label: 'Pending' },
    matched: { icon: CheckCircle2, color: 'bg-blue-50 text-blue-700 border-blue-200', label: 'Matched' },
    in_transit: { icon: Truck, color: 'bg-purple-50 text-purple-700 border-purple-200', label: 'In Transit' },
    delivered: { icon: CheckCircle2, color: 'bg-green-50 text-green-700 border-green-200', label: 'Delivered' },
    cancelled: { icon: AlertCircle, color: 'bg-red-50 text-red-700 border-red-200', label: 'Cancelled' }
};

export default function OrdersPage() {
    const { isMerchant } = useAuth();
    const [orders, setOrders] = useState([]);
    const [loading, setLoading] = useState(true);
    const [searchTerm, setSearchTerm] = useState('');
    const [statusFilter, setStatusFilter] = useState('');
    const [ratingDialogOpen, setRatingDialogOpen] = useState(false);
    const [orderToRate, setOrderToRate] = useState(null);

    useEffect(() => {
        fetchOrders();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [statusFilter]);

    const fetchOrders = async () => {
        try {
            const params = new URLSearchParams();
            if (statusFilter) params.append('status', statusFilter);
            
            const response = await axios.get(`${API}/orders?${params}`);
            setOrders(response.data);
        } catch (error) {
            console.error('Error fetching orders:', error);
            toast.error('Failed to load orders');
        } finally {
            setLoading(false);
        }
    };

    const handleRateOrder = (order) => {
        setOrderToRate(order);
        setRatingDialogOpen(true);
    };

    const filteredOrders = orders.filter(order => 
        order.tracking_code.toLowerCase().includes(searchTerm.toLowerCase()) ||
        order.pickup_location.city.toLowerCase().includes(searchTerm.toLowerCase())
    );

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="orders-title">
                            {isMerchant ? 'My Orders' : 'Jobs'}
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            {isMerchant ? 'Track your shipments and storage bookings' : 'View and manage assigned jobs'}
                        </p>
                    </div>
                    {isMerchant && (
                        <Link to="/orders/new">
                            <Button className="rounded-sm" data-testid="new-order-btn">
                                <Plus className="w-4 h-4 mr-2" />
                                New Order
                            </Button>
                        </Link>
                    )}
                </div>

                {/* Filters */}
                <div className="flex flex-col sm:flex-row gap-4">
                    <div className="relative flex-1 max-w-md">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                        <Input
                            placeholder="Search by tracking code or city..."
                            value={searchTerm}
                            onChange={(e) => setSearchTerm(e.target.value)}
                            className="pl-10 rounded-sm"
                            data-testid="orders-search"
                        />
                    </div>
                    <div className="flex gap-2">
                        {['', 'pending', 'in_transit', 'delivered'].map((status) => (
                            <Button
                                key={status}
                                variant={statusFilter === status ? 'default' : 'outline'}
                                size="sm"
                                onClick={() => setStatusFilter(status)}
                                className="rounded-sm"
                                data-testid={`filter-${status || 'all'}`}
                            >
                                {status === '' ? 'All' : statusConfig[status]?.label || status}
                            </Button>
                        ))}
                    </div>
                </div>

                {/* Orders List */}
                {loading ? (
                    <div className="space-y-4">
                        {[1, 2, 3].map(i => (
                            <div key={i} className="h-32 bg-muted rounded-sm animate-pulse" />
                        ))}
                    </div>
                ) : filteredOrders.length === 0 ? (
                    <Card className="rounded-sm">
                        <CardContent className="flex flex-col items-center justify-center py-12">
                            <Package className="w-12 h-12 text-muted-foreground mb-4" />
                            <h3 className="font-heading font-bold text-lg mb-2">No Orders Yet</h3>
                            <p className="text-muted-foreground text-center mb-4">
                                {isMerchant 
                                    ? 'Create your first order to start shipping.' 
                                    : 'No jobs assigned to your assets yet.'}
                            </p>
                            {isMerchant && (
                                <Link to="/orders/new">
                                    <Button className="rounded-sm">
                                        <Plus className="w-4 h-4 mr-2" />
                                        Create Order
                                    </Button>
                                </Link>
                            )}
                        </CardContent>
                    </Card>
                ) : (
                    <div className="space-y-4">
                        {filteredOrders.map((order) => {
                            const StatusIcon = statusConfig[order.status]?.icon || Clock;
                            return (
                                <Card key={order.id} className="rounded-sm" data-testid="order-card">
                                    <CardContent className="p-6">
                                        <div className="flex flex-col lg:flex-row lg:items-center gap-4">
                                            {/* Order Info */}
                                            <div className="flex-1 space-y-3">
                                                <div className="flex items-center gap-4">
                                                    <code className="font-mono text-sm bg-muted px-2 py-1 rounded" data-testid="order-tracking-code">
                                                        {order.tracking_code}
                                                    </code>
                                                    <Badge variant="outline" className={statusConfig[order.status]?.color}>
                                                        <StatusIcon className="w-3 h-3 mr-1" />
                                                        {statusConfig[order.status]?.label}
                                                    </Badge>
                                                    <Badge variant="outline">
                                                        {order.order_type}
                                                    </Badge>
                                                    {order.handover?.awaiting_vendor_confirmation && (
                                                        <Badge className="bg-amber-100 text-amber-800 border border-amber-300 animate-pulse" data-testid="awaiting-pickup-badge">
                                                            <PackageCheck className="w-3 h-3 mr-1" />
                                                            Driver at pickup · {order.handover.pickup_driver_item_count} item(s)
                                                        </Badge>
                                                    )}
                                                </div>
                                                
                                                <div className="flex items-center gap-6 text-sm">
                                                    <div className="flex items-center gap-2">
                                                        <MapPin className="w-4 h-4 text-muted-foreground" />
                                                        <span>{order.pickup_location.city}</span>
                                                    </div>
                                                    {order.delivery_location && (
                                                        <>
                                                            <ArrowRight className="w-4 h-4 text-muted-foreground" />
                                                            <span>{order.delivery_location.city}</span>
                                                        </>
                                                    )}
                                                </div>

                                                <div className="flex flex-wrap gap-2">
                                                    {order.items.map((item, i) => (
                                                        <span key={i} className="text-sm bg-secondary px-2 py-1 rounded">
                                                            {item.quantity} {item.unit} {item.name}
                                                        </span>
                                                    ))}
                                                </div>
                                            </div>

                                            {/* Price & Actions */}
                                            <div className="flex flex-row lg:flex-col items-center lg:items-end gap-4">
                                                <div className="text-right">
                                                    <div className="text-sm text-muted-foreground">Total</div>
                                                    <div className="font-heading font-bold text-xl">
                                                        {formatNaira(order.total_price)}
                                                    </div>
                                                </div>
                                                <div className="flex gap-2">
                                                    {/* Rating for delivered orders */}
                                                    {order.status === 'delivered' && isMerchant && !order.driver_rating && (
                                                        <Button 
                                                            variant="outline" 
                                                            size="sm" 
                                                            className="rounded-sm border-yellow-300 text-yellow-600 hover:bg-yellow-50"
                                                            onClick={() => handleRateOrder(order)}
                                                            data-testid="rate-order-btn"
                                                        >
                                                            <Star className="w-4 h-4 mr-1" />
                                                            Rate
                                                        </Button>
                                                    )}
                                                    {/* Show rating if already rated */}
                                                    {order.driver_rating && (
                                                        <div className="flex items-center gap-1 text-sm">
                                                            <Star className="w-4 h-4 fill-yellow-400 text-yellow-400" />
                                                            <span>{order.driver_rating}/5</span>
                                                        </div>
                                                    )}
                                                    <Link to={`/track/${order.tracking_code}`}>
                                                        {order.handover?.awaiting_vendor_confirmation && isMerchant ? (
                                                            <Button size="sm" className="rounded-sm bg-amber-500 hover:bg-amber-600 text-white" data-testid="confirm-pickup-link">
                                                                <PackageCheck className="w-4 h-4 mr-1" />
                                                                Confirm Pickup
                                                            </Button>
                                                        ) : (
                                                            <Button variant="outline" size="sm" className="rounded-sm">
                                                                Track Order
                                                            </Button>
                                                        )}
                                                    </Link>
                                                </div>
                                            </div>
                                        </div>
                                    </CardContent>
                                </Card>
                            );
                        })}
                    </div>
                )}

                {/* Rating Dialog */}
                <RatingDialog
                    open={ratingDialogOpen}
                    onOpenChange={setRatingDialogOpen}
                    orderId={orderToRate?.id}
                    onRated={fetchOrders}
                />
            </div>
        </DashboardLayout>
    );
}
