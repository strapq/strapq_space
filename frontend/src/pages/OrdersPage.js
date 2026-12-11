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
    PackageCheck,
    Users,
    Loader2
} from 'lucide-react';
import { toast } from 'sonner';
import { apiError } from '@/lib/apiError';
import { WhatsAppShareButton } from '@/components/orders/WhatsAppShareButton';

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
    const { user } = useAuth();
    // Senders: businesses and individuals (personal accounts can send packages too)
    const isMerchant = ['merchant', 'basic'].includes(user?.active_role);
    const [cancellingId, setCancellingId] = useState(null);
    const [orders, setOrders] = useState([]);
    const [loading, setLoading] = useState(true);
    const [searchTerm, setSearchTerm] = useState('');
    const [statusFilter, setStatusFilter] = useState('');
    const [ratingDialogOpen, setRatingDialogOpen] = useState(false);
    const [orderToRate, setOrderToRate] = useState(null);
    const [payingId, setPayingId] = useState(null);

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

    const cancelOrder = async (order) => {
        if (!window.confirm(`Cancel ${order.tracking_code}? Riders who were offered it will be told.`)) return;
        setCancellingId(order.id);
        try {
            await axios.put(`${API}/orders/${order.id}/status`, null, { params: { new_status: 'cancelled' } });
            toast.success('Order cancelled');
            fetchOrders();
        } catch (error) {
            toast.error(apiError(error, 'Could not cancel this order'));
        } finally {
            setCancellingId(null);
        }
    };

    // Sender picks how the rider is paid once the price is agreed: cash or bank transfer
    const canChangePayment = (o) => o.order_type !== 'storage' && !['delivered', 'completed', 'cancelled'].includes(o.status);
    const setPaymentMethod = async (order, method) => {
        if (order.payment_method === method) return;
        setPayingId(order.id);
        try {
            await axios.put(`${API}/orders/${order.id}/payment-method`, { payment_method: method });
            setOrders((prev) => prev.map((o) => (o.id === order.id ? { ...o, payment_method: method } : o)));
            toast.success(method === 'cash' ? 'Rider will be paid in cash' : 'Rider will be paid by bank transfer');
        } catch (error) {
            toast.error(apiError(error, 'Could not update the payment method'));
        } finally {
            setPayingId(null);
        }
    };

    // Still waiting for a rider (no one has accepted yet)
    const awaitingRider = (o) => ['pending', 'dispatched'].includes(o.status) && !o.assigned_driver_id && o.order_type !== 'storage';
    const cancellable = (o) => ['pending', 'dispatched', 'matched'].includes(o.status) && !o.handover?.pickup_verified;

    const term = searchTerm.toLowerCase();
    const filteredOrders = orders.filter(order =>
        (order.tracking_code || '').toLowerCase().includes(term) ||
        (order.pickup_location?.city || '').toLowerCase().includes(term) ||
        (order.delivery_location?.city || '').toLowerCase().includes(term) ||
        (order.recipient_name || '').toLowerCase().includes(term)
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
                                                    {order.order_type === 'delivery' && !order.is_instant && (
                                                        <Badge className="bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-50" data-testid="later-badge">
                                                            {order.return_trip_id ? 'Return trip' : 'Later'} · {order.preferred_date}{order.date_window_end ? ` – ${order.date_window_end}` : ''}
                                                        </Badge>
                                                    )}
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
                                                        <span>{order.pickup_location?.city || order.pickup_location?.address || 'Pickup'}</span>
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
                                                        <span key={i} className="text-sm bg-secondary px-2 py-1 rounded inline-flex items-center gap-1.5">
                                                            {item.image_url && (
                                                                <a href={item.image_url} target="_blank" rel="noopener noreferrer">
                                                                    <img src={item.image_url} alt={item.name || 'Item photo'} className="w-6 h-6 rounded-sm object-cover" loading="lazy" />
                                                                </a>
                                                            )}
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
                                                    {order.order_type !== 'storage' && (
                                                        isMerchant && canChangePayment(order) ? (
                                                            <div className="mt-1 inline-flex rounded-sm border text-xs overflow-hidden" role="group" aria-label="Payment method" data-testid="payment-method-toggle">
                                                                {['cash', 'transfer'].map((m) => (
                                                                    <button
                                                                        key={m}
                                                                        type="button"
                                                                        disabled={payingId === order.id}
                                                                        onClick={() => setPaymentMethod(order, m)}
                                                                        className={`px-2 py-0.5 ${(order.payment_method || 'cash') === m ? 'bg-primary text-primary-foreground' : 'bg-background hover:bg-muted'}`}
                                                                        data-testid={`payment-${m}`}
                                                                    >
                                                                        {m === 'cash' ? 'Cash' : 'Transfer'}
                                                                    </button>
                                                                ))}
                                                            </div>
                                                        ) : (
                                                            <div className="text-xs text-muted-foreground mt-1">
                                                                Paid by {(order.payment_method || 'cash') === 'cash' ? 'cash' : 'transfer'}
                                                            </div>
                                                        )
                                                    )}
                                                </div>
                                                <div className="flex flex-wrap gap-2 justify-end">
                                                    {isMerchant && awaitingRider(order) && (
                                                        <Link to={`/orders/${order.id}`}>
                                                            <Button size="sm" className="rounded-sm" data-testid="find-riders-btn">
                                                                <Users className="w-4 h-4 mr-1" />
                                                                {order.is_instant === false
                                                                    ? (order.offers_count ? `View ${order.offers_count} offer${order.offers_count === 1 ? '' : 's'}` : 'Waiting for offers')
                                                                    : 'Find riders'}
                                                            </Button>
                                                        </Link>
                                                    )}
                                                    {isMerchant && cancellable(order) && (
                                                        <Button
                                                            variant="ghost"
                                                            size="sm"
                                                            className="rounded-sm text-destructive"
                                                            onClick={() => cancelOrder(order)}
                                                            disabled={cancellingId === order.id}
                                                            data-testid="cancel-order-btn"
                                                        >
                                                            {cancellingId === order.id ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Cancel'}
                                                        </Button>
                                                    )}
                                                    {isMerchant && order.order_type !== 'storage' && !['delivered', 'completed', 'cancelled'].includes(order.status) && (
                                                        <WhatsAppShareButton
                                                            trackingCode={order.tracking_code}
                                                            recipientPhone={order.recipient_phone}
                                                            recipientName={order.recipient_name}
                                                            orderId={order.assigned_driver_id && ['matched', 'in_transit'].includes(order.status) ? order.id : undefined}
                                                            label={order.recipient_phone ? 'WhatsApp recipient' : 'Share on WhatsApp'}
                                                        />
                                                    )}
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
                                                    {order.order_type !== 'storage' && (
                                                        <Link to={`/support?order=${order.id}`} className="text-xs text-muted-foreground hover:text-foreground self-center" data-testid="report-problem-link">
                                                            Report a problem
                                                        </Link>
                                                    )}
                                                    <Link to={`/track/${order.tracking_code}`}>
                                                        {order.handover?.awaiting_vendor_confirmation && isMerchant ? (
                                                            <Button size="sm" className="rounded-sm bg-amber-500 hover:bg-amber-600 text-white" data-testid="confirm-pickup-link">
                                                                <PackageCheck className="w-4 h-4 mr-1" />
                                                                Confirm Pickup
                                                            </Button>
                                                        ) : (
                                                            <Button variant="outline" size="sm" className="rounded-sm">
                                                                {order.assigned_driver_id && !['delivered', 'completed', 'cancelled'].includes(order.status) ? 'Track & chat' : 'Track Order'}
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
                    driverId={orderToRate?.assigned_driver_id}
                    driverName={orderToRate?.assigned_driver_name}
                    alreadySaved={!!orderToRate?.driver_is_saved}
                    onRated={fetchOrders}
                />
            </div>
        </DashboardLayout>
    );
}
