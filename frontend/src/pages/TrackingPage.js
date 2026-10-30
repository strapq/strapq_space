import { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { QRHandshakeDialog, QRCodeDisplay } from '@/components/QRHandshake';
import { useAuth } from '@/contexts/AuthContext';
import { 
    Package, 
    Truck, 
    CheckCircle2, 
    Clock,
    MapPin,
    ArrowRight,
    ArrowLeft,
    AlertCircle,
    Navigation,
    Phone,
    User,
    QrCode,
    ScanLine
} from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const statusConfig = {
    pending:         { icon: Clock,         color: 'bg-amber-100 text-amber-800',   label: 'Pending',         progress: 15,  step: 0 },
    matched:         { icon: CheckCircle2,  color: 'bg-blue-100 text-blue-800',     label: 'Matched',         progress: 35,  step: 1 },
    driver_assigned: { icon: User,          color: 'bg-indigo-100 text-indigo-800', label: 'Driver Assigned', progress: 55,  step: 2 },
    in_transit:      { icon: Truck,         color: 'bg-purple-100 text-purple-800', label: 'In Transit',      progress: 80,  step: 3 },
    delivered:       { icon: CheckCircle2,  color: 'bg-green-100 text-green-800',   label: 'Delivered',       progress: 100, step: 4 },
    cancelled:       { icon: AlertCircle,   color: 'bg-red-100 text-red-800',       label: 'Cancelled',       progress: 0,   step: -1 }
};

const TIMELINE_STEPS = [
    { key: 'pending',         label: 'Order Placed',    icon: Package },
    { key: 'matched',         label: 'Matched',         icon: CheckCircle2 },
    { key: 'driver_assigned', label: 'Driver Assigned', icon: User },
    { key: 'in_transit',      label: 'In Transit',      icon: Truck },
    { key: 'delivered',       label: 'Delivered',       icon: CheckCircle2 },
];

const phaseConfig = {
    arriving: { 
        color: 'bg-green-100 text-green-700', 
        label: 'Almost there!',
        description: 'Driver is less than 1km away'
    },
    close: { 
        color: 'bg-emerald-100 text-emerald-700', 
        label: 'Getting close',
        description: 'Driver is within 10km'
    },
    medium: { 
        color: 'bg-amber-100 text-amber-700', 
        label: 'On the way',
        description: 'Driver is within 100km'
    },
    far: { 
        color: 'bg-orange-100 text-orange-700', 
        label: 'In transit',
        description: 'Driver is within 500km'
    },
    very_far: { 
        color: 'bg-slate-100 text-slate-700', 
        label: 'Long haul',
        description: 'Driver is over 500km away'
    }
};

export default function TrackingPage() {
    const { trackingCode } = useParams();
    const { user } = useAuth();
    const [tracking, setTracking] = useState(null);
    const [qrCodes, setQrCodes] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [pollInterval, setPollInterval] = useState(30000); // Default 30s
    const pollTimerRef = useRef(null);
    const [lastUpdate, setLastUpdate] = useState(null);
    const [qrDialogOpen, setQrDialogOpen] = useState(false);
    const [qrCodeType, setQrCodeType] = useState('pickup');

    const fetchTracking = useCallback(async () => {
        try {
            const response = await axios.get(`${API}/orders/track/${trackingCode}/live`);
            setTracking(response.data);
            setLastUpdate(new Date());
            
            // Adaptive polling: update interval based on phase
            const newInterval = (response.data.poll_interval || 30) * 1000;
            if (newInterval !== pollInterval) {
                setPollInterval(newInterval);
            }
            
            setError(null);
        } catch (err) {
            if (err.response?.status === 404) {
                setError('Order not found');
            } else {
                console.error('Tracking fetch error:', err);
            }
        } finally {
            setLoading(false);
        }
    }, [trackingCode, pollInterval]); // eslint-disable-line react-hooks/exhaustive-deps

    const fetchQRCodes = useCallback(async () => {
        if (!tracking?.id) return;
        try {
            const response = await axios.get(`${API}/orders/${tracking.id}/qr-codes`);
            setQrCodes(response.data);
        } catch (err) {
            console.error('QR codes fetch error:', err);
        }
    }, [tracking?.id]);

    useEffect(() => {
        fetchTracking();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // Fetch QR codes when tracking data is available
    useEffect(() => {
        if (tracking?.id && user) {
            fetchQRCodes();
        }
    }, [tracking?.id, user, fetchQRCodes]);

    // Adaptive polling
    useEffect(() => {
        // Only poll if order is in transit
        if (tracking?.status === 'in_transit') {
            pollTimerRef.current = setInterval(fetchTracking, pollInterval);
            
            return () => {
                if (pollTimerRef.current) {
                    clearInterval(pollTimerRef.current);
                }
            };
        }
    }, [tracking?.status, pollInterval, fetchTracking]);

    const handleQRVerified = () => {
        fetchTracking();
        fetchQRCodes();
        toast.success('Verification successful!');
    };

    const openQRScanner = (type) => {
        setQrCodeType(type);
        setQrDialogOpen(true);
    };

    if (loading) {
        return (
            <div className="min-h-screen bg-background flex items-center justify-center">
                <div className="animate-pulse text-muted-foreground">Loading tracking info...</div>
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
                            We couldn&apos;t find an order with tracking code: {trackingCode}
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
    const phase = phaseConfig[tracking?.phase] || null;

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

                <Card className="rounded-sm mb-6">
                    <CardContent className="p-8">
                        {/* Status Badge */}
                        <div className="flex justify-center gap-3 mb-8">
                            <Badge className={`${status.color} text-lg px-6 py-2`} data-testid="tracking-status">
                                <StatusIcon className="w-5 h-5 mr-2" />
                                {status.label}
                            </Badge>
                            {phase && tracking?.status === 'in_transit' && (
                                <Badge className={`${phase.color} text-lg px-6 py-2`} data-testid="tracking-phase">
                                    <Navigation className="w-5 h-5 mr-2" />
                                    {phase.label}
                                </Badge>
                            )}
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

                        {/* Step Timeline */}
                        <div className="mb-8">
                            <div className="flex items-center gap-0">
                                {TIMELINE_STEPS.map((step, idx) => {
                                    const currentStep = status.step ?? 0;
                                    const StepIcon = step.icon;
                                    const isDone = currentStep > idx;
                                    const isActive = currentStep === idx;
                                    const isLast = idx === TIMELINE_STEPS.length - 1;
                                    return (
                                        <div key={step.key} className="flex items-center" style={{ flex: isLast ? 'none' : 1 }}>
                                            <div className="flex flex-col items-center gap-1.5">
                                                <div className={`w-9 h-9 rounded-full flex items-center justify-center border-2 transition-all ${
                                                    isDone ? 'bg-emerald-500 border-emerald-500' :
                                                    isActive ? 'bg-primary border-primary' :
                                                    'bg-muted border-muted-foreground/30'
                                                }`}>
                                                    <StepIcon className={`w-4 h-4 ${isDone || isActive ? 'text-white' : 'text-muted-foreground'}`}/>
                                                </div>
                                                <span className={`text-xs text-center leading-tight ${isActive ? 'font-semibold text-primary' : isDone ? 'text-emerald-600' : 'text-muted-foreground'}`}>
                                                    {step.label}
                                                </span>
                                            </div>
                                            {!isLast && (
                                                <div className={`flex-1 h-0.5 mx-1 mt-[-14px] transition-all ${isDone ? 'bg-emerald-400' : 'bg-muted'}`}/>
                                            )}
                                        </div>
                                    );
                                })}
                            </div>
                        </div>

                        {/* Route Summary (pickup → delivery) */}
                        {(tracking?.pickup_city || tracking?.delivery_city) && (
                            <div className="flex items-center gap-3 bg-muted/50 rounded-sm p-4 mb-6">
                                <div className="flex-1">
                                    <p className="text-xs text-muted-foreground mb-0.5">From</p>
                                    <p className="font-medium flex items-center gap-1">
                                        <MapPin className="w-3.5 h-3.5 text-emerald-600"/>
                                        {[tracking.pickup_address, tracking.pickup_city, tracking.pickup_state].filter(Boolean).join(', ') || 'Origin'}
                                    </p>
                                </div>
                                <ArrowRight className="w-5 h-5 text-muted-foreground flex-shrink-0"/>
                                <div className="flex-1 text-right">
                                    <p className="text-xs text-muted-foreground mb-0.5">To</p>
                                    <p className="font-medium flex items-center justify-end gap-1">
                                        <MapPin className="w-3.5 h-3.5 text-red-500"/>
                                        {[tracking.delivery_address, tracking.delivery_city, tracking.delivery_state].filter(Boolean).join(', ') || 'Destination'}
                                    </p>
                                </div>
                            </div>
                        )}

                        {/* Live Tracking Info */}
                        {tracking?.status === 'in_transit' && tracking?.current_location && (
                            <div className="bg-secondary/50 rounded-sm p-6 mb-6">
                                <h3 className="font-heading font-bold text-lg mb-4 flex items-center gap-2">
                                    <Truck className="w-5 h-5" />
                                    Live Tracking
                                </h3>
                                
                                <div className="grid md:grid-cols-3 gap-4">
                                    {tracking.distance_km !== null && (
                                        <div className="text-center p-4 bg-card rounded-sm">
                                            <div className="text-2xl font-heading font-bold text-primary">
                                                {tracking.distance_km} km
                                            </div>
                                            <div className="text-sm text-muted-foreground">Distance away</div>
                                        </div>
                                    )}
                                    
                                    {tracking.eta_minutes !== null && (
                                        <div className="text-center p-4 bg-card rounded-sm">
                                            <div className="text-2xl font-heading font-bold text-emerald-600">
                                                {tracking.eta_minutes} min
                                            </div>
                                            <div className="text-sm text-muted-foreground">Estimated arrival</div>
                                        </div>
                                    )}
                                    
                                    <div className="text-center p-4 bg-card rounded-sm">
                                        <div className="text-sm font-medium">
                                            {phase?.description || 'Tracking active'}
                                        </div>
                                        <div className="text-xs text-muted-foreground mt-1">
                                            Updates every {pollInterval / 1000}s
                                        </div>
                                    </div>
                                </div>

                                {lastUpdate && (
                                    <div className="text-xs text-muted-foreground text-center mt-4">
                                        Last updated: {lastUpdate.toLocaleTimeString()}
                                    </div>
                                )}
                            </div>
                        )}

                        {/* Driver Info */}
                        {tracking?.asset && (
                            <div className="border rounded-sm p-4 mb-6">
                                <h4 className="font-medium mb-3">Driver Information</h4>
                                <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-3">
                                        <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center">
                                            <User className="w-5 h-5 text-primary" />
                                        </div>
                                        <div>
                                            <div className="font-medium">{tracking.asset.driver_name || 'Driver'}</div>
                                            <div className="text-sm text-muted-foreground">
                                                {tracking.asset.name} ({tracking.asset.type})
                                            </div>
                                        </div>
                                    </div>
                                    {tracking.asset.driver_phone && (
                                        <a href={`tel:${tracking.asset.driver_phone}`}>
                                            <Button variant="outline" size="sm" className="rounded-sm">
                                                <Phone className="w-4 h-4 mr-2" />
                                                Call
                                            </Button>
                                        </a>
                                    )}
                                </div>
                            </div>
                        )}

                        {/* QR Verification Section */}
                        {user && qrCodes && (tracking?.status === 'matched' || tracking?.status === 'in_transit') && (
                            <div className="border rounded-sm p-4 mb-6 bg-gradient-to-r from-primary/5 to-transparent">
                                <h4 className="font-medium mb-3 flex items-center gap-2">
                                    <QrCode className="w-5 h-5 text-primary" />
                                    QR Verification
                                </h4>
                                <p className="text-sm text-muted-foreground mb-4">
                                    Use QR codes to verify pickup and delivery handoffs
                                </p>
                                
                                <div className="grid sm:grid-cols-2 gap-4">
                                    {/* Pickup Verification */}
                                    <div className={`border rounded-sm p-4 ${qrCodes.pickup.verified ? 'bg-green-50 border-green-200' : 'bg-white'}`}>
                                        <div className="flex items-center justify-between mb-2">
                                            <span className="text-sm font-medium">Pickup</span>
                                            {qrCodes.pickup.verified ? (
                                                <Badge variant="secondary" className="bg-green-100 text-green-700">
                                                    <CheckCircle2 className="w-3 h-3 mr-1" />
                                                    Verified
                                                </Badge>
                                            ) : (
                                                <Badge variant="outline">Pending</Badge>
                                            )}
                                        </div>
                                        {qrCodes.pickup.verified ? (
                                            <p className="text-xs text-muted-foreground">
                                                Verified at {new Date(qrCodes.pickup.verified_at).toLocaleString()}
                                            </p>
                                        ) : (
                                            <div className="space-y-2">
                                                <div className="text-center p-3 bg-secondary rounded">
                                                    <code className="font-mono text-lg font-bold tracking-widest">
                                                        {qrCodes.pickup.code}
                                                    </code>
                                                </div>
                                                <Button 
                                                    size="sm" 
                                                    variant="outline"
                                                    className="w-full rounded-sm"
                                                    onClick={() => openQRScanner('pickup')}
                                                    data-testid="scan-pickup-btn"
                                                >
                                                    <ScanLine className="w-4 h-4 mr-2" />
                                                    Scan to Verify
                                                </Button>
                                            </div>
                                        )}
                                    </div>

                                    {/* Delivery Verification */}
                                    <div className={`border rounded-sm p-4 ${qrCodes.delivery.verified ? 'bg-green-50 border-green-200' : 'bg-white'}`}>
                                        <div className="flex items-center justify-between mb-2">
                                            <span className="text-sm font-medium">Delivery</span>
                                            {qrCodes.delivery.verified ? (
                                                <Badge variant="secondary" className="bg-green-100 text-green-700">
                                                    <CheckCircle2 className="w-3 h-3 mr-1" />
                                                    Verified
                                                </Badge>
                                            ) : (
                                                <Badge variant="outline">Pending</Badge>
                                            )}
                                        </div>
                                        {qrCodes.delivery.verified ? (
                                            <p className="text-xs text-muted-foreground">
                                                Verified at {new Date(qrCodes.delivery.verified_at).toLocaleString()}
                                            </p>
                                        ) : (
                                            <div className="space-y-2">
                                                <div className="text-center p-3 bg-secondary rounded">
                                                    <code className="font-mono text-lg font-bold tracking-widest">
                                                        {qrCodes.delivery.code}
                                                    </code>
                                                </div>
                                                <Button 
                                                    size="sm" 
                                                    variant="outline"
                                                    className="w-full rounded-sm"
                                                    onClick={() => openQRScanner('delivery')}
                                                    disabled={!qrCodes.pickup.verified}
                                                    data-testid="scan-delivery-btn"
                                                >
                                                    <ScanLine className="w-4 h-4 mr-2" />
                                                    {qrCodes.pickup.verified ? 'Scan to Verify' : 'Verify Pickup First'}
                                                </Button>
                                            </div>
                                        )}
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* Order Details */}
                        <div className="grid md:grid-cols-2 gap-6">
                            <div className="space-y-4">
                                <h3 className="font-heading font-bold">Order Details</h3>
                                <div className="flex justify-between py-2 border-b">
                                    <span className="text-muted-foreground">Order Type</span>
                                    <span className="font-medium capitalize">{tracking?.order_type}</span>
                                </div>
                                <div className="flex justify-between py-2 border-b">
                                    <span className="text-muted-foreground">Pickup</span>
                                    <span className="font-medium">{tracking?.pickup_city}</span>
                                </div>
                                {tracking?.delivery_city && (
                                    <div className="flex justify-between py-2 border-b">
                                        <span className="text-muted-foreground">Delivery</span>
                                        <span className="font-medium">{tracking?.delivery_city}</span>
                                    </div>
                                )}
                            </div>

                            <div className="space-y-4">
                                <h3 className="font-heading font-bold">Timeline</h3>
                                <div className="space-y-3">
                                    {['pending', 'matched', 'in_transit', 'delivered'].map((s, i) => {
                                        const stepStatus = statusConfig[s];
                                        const isActive = Object.keys(statusConfig).indexOf(tracking?.status) >= i;
                                        const isCurrent = tracking?.status === s;
                                        const StepIcon = stepStatus.icon;
                                        return (
                                            <div key={s} className={`flex items-center gap-3 ${!isActive && 'opacity-40'}`}>
                                                <div className={`w-8 h-8 rounded-full flex items-center justify-center ${isActive ? 'bg-primary text-primary-foreground' : 'bg-muted'} ${isCurrent ? 'ring-2 ring-primary ring-offset-2' : ''}`}>
                                                    <StepIcon className="w-4 h-4" />
                                                </div>
                                                <span className="font-medium">{stepStatus.label}</span>
                                                {isCurrent && (
                                                    <span className="text-xs bg-primary/10 text-primary px-2 py-0.5 rounded">Current</span>
                                                )}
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

            {/* QR Scanner Dialog */}
            {tracking?.id && (
                <QRHandshakeDialog
                    open={qrDialogOpen}
                    onOpenChange={setQrDialogOpen}
                    orderId={tracking.id}
                    codeType={qrCodeType}
                    onVerified={handleQRVerified}
                />
            )}
        </div>
    );
}
