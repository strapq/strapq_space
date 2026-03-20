import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { 
    Package, 
    Truck, 
    CheckCircle2, 
    Clock,
    MapPin,
    ArrowRight,
    ArrowLeft,
    AlertCircle
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const statusConfig = {
    pending: { icon: Clock, color: 'bg-amber-100 text-amber-800', label: 'Pending', progress: 25 },
    matched: { icon: CheckCircle2, color: 'bg-blue-100 text-blue-800', label: 'Matched', progress: 50 },
    in_transit: { icon: Truck, color: 'bg-purple-100 text-purple-800', label: 'In Transit', progress: 75 },
    delivered: { icon: CheckCircle2, color: 'bg-green-100 text-green-800', label: 'Delivered', progress: 100 },
    cancelled: { icon: AlertCircle, color: 'bg-red-100 text-red-800', label: 'Cancelled', progress: 0 }
};

export default function TrackingPage() {
    const { trackingCode } = useParams();
    const [tracking, setTracking] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        fetchTracking();
    }, [trackingCode]);

    const fetchTracking = async () => {
        try {
            const response = await axios.get(`${API}/orders/track/${trackingCode}`);
            setTracking(response.data);
        } catch (err) {
            setError('Order not found');
        } finally {
            setLoading(false);
        }
    };

    if (loading) {
        return (
            <div className="min-h-screen bg-background flex items-center justify-center">
                <div className="animate-pulse text-muted-foreground">Loading...</div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="min-h-screen bg-background flex items-center justify-center p-4">
                <Card className="max-w-md w-full rounded-sm">
                    <CardContent className="py-12 text-center">
                        <AlertCircle className="w-12 h-12 mx-auto text-red-500 mb-4" />
                        <h2 className="font-heading font-bold text-xl mb-2">Order Not Found</h2>
                        <p className="text-muted-foreground mb-6">
                            We couldn't find an order with tracking code: {trackingCode}
                        </p>
                        <Link to="/">
                            <Button variant="outline" className="rounded-sm">
                                <ArrowLeft className="w-4 h-4 mr-2" />
                                Go Home
                            </Button>
                        </Link>
                    </CardContent>
                </Card>
            </div>
        );
    }

    const status = statusConfig[tracking?.status] || statusConfig.pending;
    const StatusIcon = status.icon;

    return (
        <div className="min-h-screen bg-background">
            {/* Header */}
            <nav className="border-b">
                <div className="max-w-4xl mx-auto px-6 py-4 flex items-center justify-between">
                    <Link to="/" className="flex items-center gap-2">
                        <div className="w-8 h-8 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-5 h-5 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-xl">strapQ</span>
                    </Link>
                    <Link to="/login">
                        <Button variant="outline" size="sm" className="rounded-sm">
                            Sign In
                        </Button>
                    </Link>
                </div>
            </nav>

            {/* Tracking Content */}
            <div className="max-w-4xl mx-auto px-6 py-12">
                <div className="text-center mb-8">
                    <h1 className="font-heading font-bold text-3xl mb-2" data-testid="tracking-title">Track Your Order</h1>
                    <code className="font-mono text-lg bg-muted px-4 py-2 rounded" data-testid="tracking-code-display">
                        {tracking?.tracking_code}
                    </code>
                </div>

                <Card className="rounded-sm mb-8">
                    <CardContent className="p-8">
                        {/* Status Badge */}
                        <div className="flex justify-center mb-8">
                            <Badge className={`${status.color} text-lg px-6 py-2`} data-testid="tracking-status">
                                <StatusIcon className="w-5 h-5 mr-2" />
                                {status.label}
                            </Badge>
                        </div>

                        {/* Progress Bar */}
                        <div className="mb-8">
                            <div className="h-2 bg-muted rounded-full overflow-hidden">
                                <div 
                                    className="h-full bg-primary transition-all duration-500"
                                    style={{ width: `${status.progress}%` }}
                                />
                            </div>
                            <div className="flex justify-between mt-2 text-xs text-muted-foreground">
                                <span>Order Placed</span>
                                <span>Matched</span>
                                <span>In Transit</span>
                                <span>Delivered</span>
                            </div>
                        </div>

                        {/* Order Details */}
                        <div className="grid md:grid-cols-2 gap-6">
                            <div className="space-y-4">
                                <h3 className="font-heading font-bold">Order Details</h3>
                                <div className="flex justify-between py-2 border-b">
                                    <span className="text-muted-foreground">Order Type</span>
                                    <span className="font-medium capitalize">{tracking?.order_type}</span>
                                </div>
                                {tracking?.estimated_delivery && (
                                    <div className="flex justify-between py-2 border-b">
                                        <span className="text-muted-foreground">Est. Delivery</span>
                                        <span className="font-medium">{tracking?.estimated_delivery}</span>
                                    </div>
                                )}
                            </div>

                            <div className="space-y-4">
                                <h3 className="font-heading font-bold">Timeline</h3>
                                <div className="space-y-3">
                                    {['pending', 'matched', 'in_transit', 'delivered'].map((s, i) => {
                                        const stepStatus = statusConfig[s];
                                        const isActive = Object.keys(statusConfig).indexOf(tracking?.status) >= i;
                                        const StepIcon = stepStatus.icon;
                                        return (
                                            <div key={s} className={`flex items-center gap-3 ${!isActive && 'opacity-40'}`}>
                                                <div className={`w-8 h-8 rounded-full flex items-center justify-center ${isActive ? 'bg-primary text-primary-foreground' : 'bg-muted'}`}>
                                                    <StepIcon className="w-4 h-4" />
                                                </div>
                                                <span className="font-medium">{stepStatus.label}</span>
                                            </div>
                                        );
                                    })}
                                </div>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                <div className="text-center">
                    <p className="text-muted-foreground mb-4">
                        Need help with your order?
                    </p>
                    <Link to="/">
                        <Button variant="outline" className="rounded-sm">
                            Contact Support
                        </Button>
                    </Link>
                </div>
            </div>
        </div>
    );
}
