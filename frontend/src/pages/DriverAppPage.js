import { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { LiveOrderPanel } from '@/components/orders/LiveOrderPanel';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { AvailabilityCard } from '@/components/driver/AvailabilityCard';
import { JobNegotiation, OrderCapacityStepper } from '@/components/driver/JobNegotiation';
import { DeliveryBoardTab } from '@/components/driver/DeliveryBoardTab';
import { ReturnTripsTab } from '@/components/driver/ReturnTripsTab';
import { UpfrontSlider, UpfrontBadge } from '@/components/UpfrontSlider';
import { DriverHandoverActions } from '@/components/handover/DriverHandoverActions';
import { usePublicConfig } from '@/hooks/usePublicConfig';
import { NotificationBell } from '@/components/NotificationBell';
import {
    Package,
    MapPin,
    Navigation,
    Phone,
    Clock,
    CheckCircle2,
    Truck,
    Play,
    Square,
    RefreshCw,
    ArrowRight,
    DollarSign,
    AlertCircle,
    Loader2,
    LogOut,
    ChevronRight,
    XCircle,
    Bell,
    Star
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
    pending: { color: 'bg-amber-100 text-amber-700', label: 'Pending' },
    matched: { color: 'bg-blue-100 text-blue-700', label: 'Assigned' },
    in_transit: { color: 'bg-purple-100 text-purple-700', label: 'In Transit' },
    delivered: { color: 'bg-green-100 text-green-700', label: 'Delivered' },
    cancelled: { color: 'bg-red-100 text-red-700', label: 'Cancelled' }
};

const HEARTBEAT_MS = 45000;      // GPS heartbeat while on shift (merely available)
const ACTIVE_HEARTBEAT_MS = 15000; // GPS heartbeat while carrying a job (near real-time tracking)
const ACTIVE_JOB_STATUSES = ['matched', 'in_transit'];

// Small product-photo thumbnails for items that carry an optional image_url
const ItemThumbs = ({ items, size = 'w-10 h-10', className = 'mb-3' }) => {
    const withImages = (items || []).filter((it) => it && it.image_url);
    if (!withImages.length) return null;
    return (
        <div className={`flex flex-wrap gap-2 ${className}`} data-testid="item-thumbs">
            {withImages.slice(0, 4).map((it, i) => (
                <a key={i} href={it.image_url} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}>
                    <img
                        src={it.image_url}
                        alt={it.name || 'Item photo'}
                        title={it.name}
                        className={`${size} rounded-sm object-cover border bg-white`}
                        loading="lazy"
                    />
                </a>
            ))}
            {withImages.length > 4 && (
                <span className="text-xs text-muted-foreground self-center">+{withImages.length - 4} more</span>
            )}
        </div>
    );
};

// Driver's net for a job: backend sends driver_payout (fee minus strapQ's commission)
const payoutOf = (job) => job?.driver_payout ?? ((job?.delivery_fee || job?.total_price || 0) * 0.98);
const OFFER_POLL_MS = 15000;     // Check for new job offers while available

// One-shot GPS fix as a promise (used for every "go available" action)
const getCurrentPosition = () => new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
        reject(new Error('Location is not supported on this device.'));
        return;
    }
    navigator.geolocation.getCurrentPosition(
        (p) => resolve({
            lat: p.coords.latitude,
            lng: p.coords.longitude,
            accuracy: p.coords.accuracy,
            speed: p.coords.speed != null ? p.coords.speed * 3.6 : null,
            heading: p.coords.heading,
        }),
        (err) => reject(new Error(err.code === 1
            ? 'Location permission denied. Enable location access to go available.'
            : 'Could not get your location. Move to an open area and try again.')),
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 10000 }
    );
});

export default function DriverAppPage() {
    const { user, logout } = useAuth();
    const { require_delivery_code: requireCode } = usePublicConfig();
    const [activeTab, setActiveTab] = useState('pending');
    const [upfrontByJob, setUpfrontByJob] = useState({});      // job id -> upfront % before accepting
    const [pendingJobs, setPendingJobs] = useState([]);
    const [activeJobs, setActiveJobs] = useState([]);
    const [selectedJob, setSelectedJob] = useState(null);
    const [loading, setLoading] = useState(true);
    const [availability, setAvailability] = useState(null);
    const [availabilityAction, setAvailabilityAction] = useState(null);
    const [currentLocation, setCurrentLocation] = useState(null);
    const [locationError, setLocationError] = useState(null);
    const [stats, setStats] = useState({ completed: 0, earnings: 0, in_transit: 0 });
    const [rejectDialogOpen, setRejectDialogOpen] = useState(false);
    const [rejectReason, setRejectReason] = useState('');
    const [jobToReject, setJobToReject] = useState(null);
    const [submitting, setSubmitting] = useState(false);
    const [prefs, setPrefs] = useState(null);
    const locationRef = useRef(null);

    const driverStatus = availability?.status || 'offline';
    const onShift = driverStatus !== 'offline';
    const hasActiveJob = activeJobs.some((j) => ACTIVE_JOB_STATUSES.includes(j.status));

    const fetchAvailability = useCallback(async () => {
        try {
            const response = await axios.get(`${API}/driver/availability`);
            setAvailability(response.data);
        } catch (error) {
            console.error('Error fetching availability:', error);
        }
    }, []);

    // Multi-order preference (how many jobs the driver carries at once)
    const fetchPrefs = useCallback(async () => {
        try {
            const response = await axios.get(`${API}/driver/preferences`);
            setPrefs(response.data);
        } catch (error) {
            console.error('Error fetching driver preferences:', error);
        }
    }, []);

    // Fetch pending jobs (live offers that need accept/reject)
    const fetchPendingJobs = useCallback(async () => {
        try {
            const response = await axios.get(`${API}/driver/pending-jobs`);
            setPendingJobs(response.data.pending_jobs || []);
        } catch (error) {
            console.error('Error fetching pending jobs:', error);
        }
    }, []);

    // Fetch driver's accepted jobs
    const fetchJobs = useCallback(async () => {
        try {
            const response = await axios.get(`${API}/driver/jobs`);
            setActiveJobs(response.data.jobs || []);
            setStats({
                completed: response.data.stats?.completed || 0,
                in_transit: response.data.stats?.in_transit || 0,
                earnings: response.data.stats?.earnings || 0
            });
        } catch (error) {
            console.error('Error fetching jobs:', error);
            toast.error('Failed to load jobs');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        Promise.all([fetchAvailability(), fetchPendingJobs(), fetchJobs(), fetchPrefs()]);
    }, [fetchAvailability, fetchPendingJobs, fetchJobs, fetchPrefs]);

    // After a negotiation step the job may now be ours — refresh everything
    const refreshOffers = useCallback(() => {
        fetchPendingJobs();
        fetchJobs();
        fetchAvailability();
        fetchPrefs();
    }, [fetchPendingJobs, fetchJobs, fetchAvailability, fetchPrefs]);

    // Keep the open job card in sync with the latest list (released jobs disappear)
    useEffect(() => {
        setSelectedJob((current) => current ? (activeJobs.find((j) => j.id === current.id) || null) : null);
    }, [activeJobs]);

    // Available / New Trip / Offline — every "go available" captures a fresh GPS fix
    const changeAvailability = async (mode) => {
        setAvailabilityAction(mode);
        setLocationError(null);
        try {
            let body = { mode };
            if (mode !== 'offline') {
                const pos = await getCurrentPosition();
                locationRef.current = pos;
                setCurrentLocation(pos);
                body = { mode, lat: pos.lat, lng: pos.lng };
            }
            const response = await axios.post(`${API}/driver/availability`, body);
            setAvailability(response.data);
            toast.success(response.data.message);
            if (mode !== 'offline') {
                if (response.data.issues?.length) toast.warning(response.data.issues[0]);
                fetchPendingJobs();
            } else {
                setPendingJobs([]);
            }
        } catch (error) {
            const message = error.response?.data?.detail || error.message || 'Could not update availability';
            setLocationError(typeof message === 'string' ? message : 'Could not update availability');
            toast.error(typeof message === 'string' ? message : 'Could not update availability');
        } finally {
            setAvailabilityAction(null);
        }
    };

    // Push the latest GPS point. POST /api/driver/location updates the driver's
    // position for matching and adds a tracking point to every active order.
    const sendLocationUpdate = useCallback(async () => {
        const loc = locationRef.current;
        if (!loc) return;
        try {
            await axios.post(`${API}/driver/location`, {
                lat: loc.lat,
                lng: loc.lng,
                ...(loc.speed != null ? { speed: loc.speed } : {}),
                ...(loc.heading != null ? { heading: loc.heading } : {}),
            });
        } catch (error) {
            console.error('Failed to update location:', error);
        }
    }, []);

    // While on shift: watch GPS and send a heartbeat
    useEffect(() => {
        if (!onShift || !navigator.geolocation) return undefined;

        const watchId = navigator.geolocation.watchPosition(
            (p) => {
                const loc = {
                    lat: p.coords.latitude,
                    lng: p.coords.longitude,
                    accuracy: p.coords.accuracy,
                    speed: p.coords.speed != null ? p.coords.speed * 3.6 : null,
                    heading: p.coords.heading,
                };
                locationRef.current = loc;
                setCurrentLocation(loc);
            },
            (error) => setLocationError(error.message),
            { enableHighAccuracy: true, timeout: 15000, maximumAge: 10000 }
        );
        // Tighter heartbeat while carrying a job so recipients see near real-time movement
        const heartbeat = setInterval(sendLocationUpdate, hasActiveJob ? ACTIVE_HEARTBEAT_MS : HEARTBEAT_MS);

        return () => {
            navigator.geolocation.clearWatch(watchId);
            clearInterval(heartbeat);
        };
    }, [onShift, hasActiveJob, sendLocationUpdate]);

    // While available: poll for new offers (refills arrive when others reject)
    useEffect(() => {
        if (driverStatus !== 'online') return undefined;
        const poll = setInterval(fetchPendingJobs, OFFER_POLL_MS);
        return () => clearInterval(poll);
    }, [driverStatus, fetchPendingJobs]);

    // Accept job
    const acceptJob = async (jobId, upfrontPercent = 0) => {
        setSubmitting(true);
        try {
            const res = await axios.post(`${API}/driver/jobs/${jobId}/accept`, { upfront_percent: upfrontPercent || 0 });
            if (res.data?.status === 'awaiting_sender') {
                toast.success(`Sent to the sender with ${upfrontPercent}% upfront — the job is yours once they agree`);
                fetchPendingJobs();
                return;
            }
            toast.success('Job accepted! You can start the delivery now.');
            fetchPendingJobs();
            fetchJobs();
            fetchAvailability();
            setActiveTab('active');
        } catch (error) {
            const detail = error.response?.data?.detail;
            toast.error((typeof detail === 'string' ? detail : detail?.message) || 'Failed to accept job');
            fetchPendingJobs();
        } finally {
            setSubmitting(false);
        }
    };

    // Reject job
    const rejectJob = async () => {
        if (!jobToReject) return;
        setSubmitting(true);
        try {
            await axios.post(`${API}/driver/jobs/${jobToReject.id}/reject`, {
                reason: rejectReason
            });
            toast.info('Job rejected');
            setRejectDialogOpen(false);
            setRejectReason('');
            setJobToReject(null);
            fetchPendingJobs();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to reject job');
        } finally {
            setSubmitting(false);
        }
    };

    // Handover callbacks (pickup count / delivery code / release live in DriverHandoverActions)
    const refreshAfterHandover = () => {
        fetchJobs();
        fetchAvailability();
    };

    const onDelivered = async () => {
        setSelectedJob(null);
        fetchJobs();
        await fetchAvailability();
        toast.success("Tap 'Ready for New Trip' when you're set for the next job.");
    };

    if (loading) {
        return (
            <div className="min-h-screen bg-background flex items-center justify-center">
                <Loader2 className="w-8 h-8 animate-spin text-primary" />
            </div>
        );
    }

    return (
        <div className="min-h-screen bg-background pb-20">
            {/* Header */}
            <header className="sticky top-0 z-50 bg-primary text-primary-foreground p-4">
                <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                        <div className="w-10 h-10 bg-white/20 rounded-full flex items-center justify-center">
                            <Truck className="w-5 h-5" />
                        </div>
                        <div>
                            <div className="font-bold">strapQ Driver</div>
                            <div className="text-sm opacity-80 flex items-center gap-1">
                                {user?.full_name}
                                {user?.rating && (
                                    <span className="flex items-center gap-0.5 ml-2">
                                        <Star className="w-3 h-3 fill-yellow-400 text-yellow-400" />
                                        {user.rating.toFixed(1)}
                                    </span>
                                )}
                            </div>
                        </div>
                    </div>
                    <div className="flex items-center gap-2">
                        <span className="text-white [&_button]:text-white"><NotificationBell size="sm" /></span>
                        {pendingJobs.length > 0 && (
                            <div className="relative">
                                <Bell className="w-5 h-5" />
                                <span className="absolute -top-1 -right-1 w-4 h-4 bg-red-500 rounded-full text-xs flex items-center justify-center">
                                    {pendingJobs.length}
                                </span>
                            </div>
                        )}
                        <Button
                            variant="ghost"
                            size="icon"
                            onClick={logout}
                            className="text-white hover:bg-white/20"
                        >
                            <LogOut className="w-5 h-5" />
                        </Button>
                    </div>
                </div>
            </header>

            {/* Stats Cards */}
            <div className="p-4 grid grid-cols-3 gap-3">
                <Card className="rounded-sm">
                    <CardContent className="p-3 text-center">
                        <Clock className="w-5 h-5 mx-auto text-amber-600 mb-1" />
                        <div className="font-heading font-bold text-lg">{pendingJobs.length}</div>
                        <div className="text-xs text-muted-foreground">Pending</div>
                    </CardContent>
                </Card>
                <Card className="rounded-sm">
                    <CardContent className="p-3 text-center">
                        <Truck className="w-5 h-5 mx-auto text-purple-600 mb-1" />
                        <div className="font-heading font-bold text-lg">{stats.in_transit}</div>
                        <div className="text-xs text-muted-foreground">In Transit</div>
                    </CardContent>
                </Card>
                <Card className="rounded-sm">
                    <CardContent className="p-3 text-center">
                        <CheckCircle2 className="w-5 h-5 mx-auto text-green-600 mb-1" />
                        <div className="font-heading font-bold text-lg">{stats.completed}</div>
                        <div className="text-xs text-muted-foreground">Completed</div>
                    </CardContent>
                </Card>
            </div>

            {/* Availability: Go Available / Ready for New Trip / Go Offline */}
            <div className="px-4 mb-4">
                <AvailabilityCard
                    availability={availability}
                    action={availabilityAction}
                    location={currentLocation}
                    locationError={locationError}
                    onChange={changeAvailability}
                />
                <div className="mt-2">
                    <OrderCapacityStepper prefs={prefs} onSaved={(data) => { setPrefs(data); fetchAvailability(); }} />
                </div>
            </div>

            {/* Tabs for Pending / Active Jobs */}
            <div className="px-4">
                <Tabs value={activeTab} onValueChange={setActiveTab}>
                    <TabsList className="grid grid-cols-4 w-full rounded-sm">
                        <TabsTrigger value="pending" className="rounded-sm relative text-xs sm:text-sm" data-testid="tab-pending">
                            Offers
                            {pendingJobs.length > 0 && (
                                <span className="ml-1.5 w-4 h-4 bg-red-500 text-white rounded-full text-[10px] flex items-center justify-center">
                                    {pendingJobs.length}
                                </span>
                            )}
                        </TabsTrigger>
                        <TabsTrigger value="board" className="rounded-sm text-xs sm:text-sm" data-testid="tab-board">
                            Requests
                        </TabsTrigger>
                        <TabsTrigger value="return-trips" className="rounded-sm text-xs sm:text-sm" data-testid="tab-return-trips">
                            Return trip
                        </TabsTrigger>
                        <TabsTrigger value="active" className="rounded-sm text-xs sm:text-sm" data-testid="tab-active">
                            Active
                        </TabsTrigger>
                    </TabsList>

                    {/* Pending Jobs - Need Acceptance */}
                    <TabsContent value="pending" className="mt-4 space-y-3">
                        {pendingJobs.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="py-12 text-center">
                                    <Bell className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                                    <h3 className="font-medium mb-2">No Pending Jobs</h3>
                                    <p className="text-sm text-muted-foreground">
                                        {driverStatus === 'online'
                                            ? `You're available${availability?.city ? ` in ${availability.city}` : ''}. New offers will appear here automatically.`
                                            : 'Go available to start receiving job offers in your city.'}
                                    </p>
                                </CardContent>
                            </Card>
                        ) : (
                            pendingJobs.map((job) => (
                                <Card key={job.id} className="rounded-sm border-amber-200 bg-amber-50/50" data-testid="pending-job-card">
                                    <CardContent className="p-4">
                                        <div className="flex items-center justify-between mb-3">
                                            <Badge className="bg-amber-100 text-amber-700">
                                                <Clock className="w-3 h-3 mr-1" />
                                                {job.is_instant === false ? `Later · ${job.preferred_date || ''}` : 'Awaiting Response'}
                                            </Badge>
                                            {job.from_saved_customer && (
                                                <Badge className="bg-emerald-100 text-emerald-700" data-testid="saved-customer-badge">
                                                    <Star className="w-3 h-3 mr-1" /> Your customer
                                                </Badge>
                                            )}
                                            <span className="text-xs text-muted-foreground flex items-center gap-2">
                                                {job.carrier && (
                                                    <Badge variant="outline" className="border-violet-200 text-violet-700 bg-white" data-testid="job-carrier-badge">
                                                        {job.carrier}
                                                    </Badge>
                                                )}
                                                {job.tracking_code}
                                            </span>
                                        </div>

                                        {/* Route: instant = full addresses; Later = area + landmark until accepted */}
                                        <div className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1.5 text-sm mb-3">
                                            <MapPin className="w-4 h-4 text-blue-600 mt-0.5" />
                                            <div>
                                                <span className="font-medium">{job.pickup_location.address || [job.pickup_location.city, job.pickup_location.state].filter(Boolean).join(', ')}</span>
                                                {job.pickup_location.address && <span className="block text-xs text-muted-foreground">{[job.pickup_location.city, job.pickup_location.state].filter(Boolean).join(', ')}</span>}
                                                {!job.pickup_location.address && job.pickup_location.landmark && <span className="block text-xs text-muted-foreground">Landmark: {job.pickup_location.landmark}</span>}
                                            </div>
                                            <MapPin className="w-4 h-4 text-green-600 mt-0.5" />
                                            <div>
                                                <span className="font-medium">{job.delivery_location?.address || [job.delivery_location?.city, job.delivery_location?.state].filter(Boolean).join(', ') || 'Storage'}</span>
                                                {job.delivery_location?.address && <span className="block text-xs text-muted-foreground">{[job.delivery_location.city, job.delivery_location.state].filter(Boolean).join(', ')}</span>}
                                                {!job.delivery_location?.address && job.delivery_location?.landmark && <span className="block text-xs text-muted-foreground">Landmark: {job.delivery_location.landmark}</span>}
                                            </div>
                                        </div>

                                        {/* Items: quantity + unit (not weight) */}
                                        <div className="flex flex-wrap gap-1.5 mb-2">
                                            {(job.items || []).map((it, i) => (
                                                <span key={i} className="text-xs bg-white border rounded px-2 py-0.5"><span className="font-medium">{it.quantity} {it.unit}</span> {it.name}</span>
                                            ))}
                                        </div>
                                        <div className="text-sm text-muted-foreground mb-3">
                                            {job.order_type}
                                            {job.distance_km != null && (
                                                <span className="ml-1">• {job.distance_km} km to pickup • ~{job.eta_minutes} min</span>
                                            )}
                                        </div>
                                        <ItemThumbs items={job.items} />

                                        {/* Earnings */}
                                        <div className="flex items-center justify-between py-2 border-t border-b mb-3">
                                            <span className="text-muted-foreground">
                                                Your Earnings
                                                {job.payment_method && (
                                                    <Badge variant="outline" className="ml-2 text-[10px]" data-testid="job-payment-method">
                                                        {job.payment_method === 'cash' ? 'Paid in cash' : 'Paid by transfer'}
                                                    </Badge>
                                                )}
                                            </span>
                                            <span className="font-heading font-bold text-lg text-emerald-600">
                                                {formatNaira(payoutOf(job))}
                                            </span>
                                        </div>
                                        <p className="text-[11px] text-muted-foreground -mt-2 mb-3">
                                            strapQ's 2% ({formatNaira(job.commission ?? 0)}) is taken from your wallet when you accept — refunded if the job is cancelled before pickup.
                                        </p>

                                        {/* Name your price / merchant reply */}
                                        <JobNegotiation job={job} onChanged={refreshOffers} />

                                        {/* Optional upfront payment (sent to the sender to agree) */}
                                        {job.upfront_percent > 0 ? (
                                            <div className="mb-3"><UpfrontBadge percent={job.upfront_percent} price={job.delivery_fee} /> <span className="text-[11px] text-muted-foreground">agreed with the booking</span></div>
                                        ) : !job.negotiation && job.can_negotiate && (
                                            <UpfrontSlider className="mb-3" value={upfrontByJob[job.id] || 0} price={job.delivery_fee}
                                                onChange={(v) => setUpfrontByJob((m) => ({ ...m, [job.id]: v }))} testId={`accept-upfront-${job.id}`} />
                                        )}

                                        {/* Action Buttons */}
                                        <div className="grid grid-cols-2 gap-3">
                                            <Button
                                                variant="outline"
                                                className="rounded-sm border-red-200 text-red-600 hover:bg-red-50"
                                                onClick={() => {
                                                    setJobToReject(job);
                                                    setRejectDialogOpen(true);
                                                }}
                                                data-testid="reject-job-btn"
                                            >
                                                <XCircle className="w-4 h-4 mr-2" />
                                                Reject
                                            </Button>
                                            <Button
                                                className="rounded-sm bg-green-600 hover:bg-green-700"
                                                onClick={() => acceptJob(job.id, job.negotiation ? 0 : (upfrontByJob[job.id] || 0))}
                                                disabled={submitting}
                                                data-testid="accept-job-btn"
                                            >
                                                {submitting ? (
                                                    <Loader2 className="w-4 h-4 animate-spin" />
                                                ) : (
                                                    <>
                                                        <CheckCircle2 className="w-4 h-4 mr-2" />
                                                        Accept
                                                    </>
                                                )}
                                            </Button>
                                        </div>
                                    </CardContent>
                                </Card>
                            ))
                        )}
                    </TabsContent>

                    {/* Delivery Requests ("Later" deliveries) */}
                    <TabsContent value="board">
                        <DeliveryBoardTab onChanged={refreshOffers} />
                    </TabsContent>

                    {/* Return trips (any vehicle) */}
                    <TabsContent value="return-trips">
                        <ReturnTripsTab />
                    </TabsContent>

                    {/* Active Jobs */}
                    <TabsContent value="active" className="mt-4 space-y-3">
                        {/* Selected Job Detail */}
                        {selectedJob && (
                            <Card className="rounded-sm border-primary">
                                <CardHeader className="pb-2">
                                    <div className="flex items-center justify-between">
                                        <CardTitle className="text-lg">Active Delivery</CardTitle>
                                        <Button
                                            variant="ghost"
                                            size="sm"
                                            onClick={() => setSelectedJob(null)}
                                        >
                                            ✕
                                        </Button>
                                    </div>
                                </CardHeader>
                                <CardContent className="space-y-4">
                                    <div className="flex items-center gap-2">
                                        <Badge className={statusConfig[selectedJob.status]?.color}>
                                            {statusConfig[selectedJob.status]?.label}
                                        </Badge>
                                        <code className="text-xs bg-muted px-2 py-1 rounded">
                                            {selectedJob.tracking_code}
                                        </code>
                                    </div>

                                    {/* Route */}
                                    <div className="space-y-2">
                                        <div className="flex items-start gap-3">
                                            <div className="w-6 h-6 rounded-full bg-blue-100 flex items-center justify-center flex-shrink-0 mt-0.5">
                                                <div className="w-2 h-2 rounded-full bg-blue-600" />
                                            </div>
                                            <div>
                                                <div className="text-xs text-muted-foreground">PICKUP</div>
                                                <div className="font-medium">{selectedJob.pickup_location.city}</div>
                                                <div className="text-sm text-muted-foreground">{selectedJob.pickup_location.address}</div>
                                            </div>
                                        </div>
                                        <div className="ml-3 border-l-2 border-dashed h-4" />
                                        <div className="flex items-start gap-3">
                                            <div className="w-6 h-6 rounded-full bg-green-100 flex items-center justify-center flex-shrink-0 mt-0.5">
                                                <div className="w-2 h-2 rounded-full bg-green-600" />
                                            </div>
                                            <div>
                                                <div className="text-xs text-muted-foreground">DELIVERY</div>
                                                <div className="font-medium">{selectedJob.delivery_location?.city || 'N/A'}</div>
                                                <div className="text-sm text-muted-foreground">{selectedJob.delivery_location?.address}</div>
                                            </div>
                                        </div>
                                    </div>

                                    {/* Items */}
                                    <div className="bg-secondary p-3 rounded-sm">
                                        <div className="text-xs text-muted-foreground mb-1">ITEMS</div>
                                        {selectedJob.items.map((item, i) => (
                                            <div key={i} className="text-sm flex items-center gap-2 py-0.5">
                                                {item.image_url && (
                                                    <a href={item.image_url} target="_blank" rel="noopener noreferrer">
                                                        <img src={item.image_url} alt={item.name || 'Item photo'} className="w-12 h-12 rounded-sm object-cover border bg-white" loading="lazy" />
                                                    </a>
                                                )}
                                                <span>
                                                    {item.quantity} {item.unit} {item.name}
                                                    {item.requires_refrigeration && ' (Cold)'}
                                                </span>
                                            </div>
                                        ))}
                                    </div>

                                    {/* Earnings */}
                                    <div className="flex justify-between items-center py-2 border-t">
                                        <span className="text-muted-foreground">Earnings</span>
                                        <span className="font-heading font-bold text-lg text-emerald-600">
                                            {formatNaira(payoutOf(selectedJob))}
                                        </span>
                                    </div>

                                    {/* Handover: pickup count → delivery code, release before pickup */}
                                    <DriverHandoverActions
                                        job={selectedJob}
                                        requireCode={requireCode}
                                        onChanged={refreshAfterHandover}
                                        onDelivered={onDelivered}
                                    />

                                    {/* Action Buttons */}
                                    <div className="grid grid-cols-2 gap-3">
                                        {selectedJob.status === 'in_transit' && (
                                            <Button
                                                variant="outline"
                                                className="rounded-sm col-span-2"
                                                onClick={() => sendLocationUpdate()}
                                            >
                                                <RefreshCw className="w-4 h-4 mr-2" />
                                                Update Location
                                            </Button>
                                        )}
                                        {selectedJob.status === 'delivered' && selectedJob.driver_rating && (
                                            <div className="col-span-2 text-center py-2">
                                                <div className="flex items-center justify-center gap-1">
                                                    {[1, 2, 3, 4, 5].map((star) => (
                                                        <Star
                                                            key={star}
                                                            className={`w-5 h-5 ${star <= selectedJob.driver_rating ? 'fill-yellow-400 text-yellow-400' : 'text-gray-300'}`}
                                                        />
                                                    ))}
                                                </div>
                                                <p className="text-sm text-muted-foreground mt-1">Customer Rating</p>
                                            </div>
                                        )}
                                    </div>

                                    {/* Navigation Button */}
                                    {selectedJob.delivery_location && selectedJob.status === 'in_transit' && (
                                        <a
                                            href={`https://www.google.com/maps/dir/?api=1&destination=${selectedJob.delivery_location.lat || ''},${selectedJob.delivery_location.lng || ''}`}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            className="block"
                                        >
                                            <Button variant="outline" className="w-full rounded-sm">
                                                <Navigation className="w-4 h-4 mr-2" />
                                                Open in Google Maps
                                            </Button>
                                        </a>
                                    )}
                                </CardContent>
                            </Card>
                        )}

                        {/* Jobs List */}
                        {activeJobs.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="py-12 text-center">
                                    <Package className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                                    <h3 className="font-medium mb-2">No Active Jobs</h3>
                                    <p className="text-sm text-muted-foreground">
                                        Accept pending jobs to start making deliveries.
                                    </p>
                                </CardContent>
                            </Card>
                        ) : (
                            activeJobs.map((job) => (
                                <Card
                                    key={job.id}
                                    className={`rounded-sm cursor-pointer transition-all ${selectedJob?.id === job.id ? 'ring-2 ring-primary' : ''}`}
                                    onClick={() => setSelectedJob(job)}
                                    data-testid="job-card"
                                >
                                    <CardContent className="p-4">
                                        <div className="flex items-center justify-between mb-2">
                                            <Badge className={statusConfig[job.status]?.color}>
                                                {statusConfig[job.status]?.label}
                                            </Badge>
                                            <span className="text-xs text-muted-foreground">
                                                {job.tracking_code}
                                            </span>
                                        </div>
                                        <div className="flex items-center gap-2 text-sm">
                                            <MapPin className="w-4 h-4 text-muted-foreground" />
                                            <span>{job.pickup_location.city}</span>
                                            <ArrowRight className="w-4 h-4 text-muted-foreground" />
                                            <span>{job.delivery_location?.city || 'Storage'}</span>
                                        </div>
                                        <ItemThumbs items={job.items} size="w-8 h-8" className="mt-2" />
                                        <div className="flex items-center justify-between mt-3 pt-3 border-t">
                                            <span className="text-sm text-muted-foreground">
                                                {job.items.length} item(s)
                                                {job.driver_rating && (
                                                    <span className="ml-2 inline-flex items-center">
                                                        <Star className="w-3 h-3 fill-yellow-400 text-yellow-400" />
                                                        {job.driver_rating}
                                                    </span>
                                                )}
                                            </span>
                                            <span className="font-semibold text-emerald-600">
                                                {formatNaira(payoutOf(job))}
                                            </span>
                                        </div>
                                        {/* Selected active job: map, sender contact, how you're paid, chat */}
                                        {selectedJob?.id === job.id && ACTIVE_JOB_STATUSES.includes(job.status) && (
                                            <div className="mt-3 pt-3 border-t" onClick={(e) => e.stopPropagation()}>
                                                <LiveOrderPanel orderId={job.id} />
                                            </div>
                                        )}
                                    </CardContent>
                                </Card>
                            ))
                        )}
                    </TabsContent>
                </Tabs>
            </div>

            {/* Reject Dialog */}
            <Dialog open={rejectDialogOpen} onOpenChange={setRejectDialogOpen}>
                <DialogContent className="max-w-sm">
                    <DialogHeader>
                        <DialogTitle>Reject Job</DialogTitle>
                        <DialogDescription>
                            Are you sure you want to reject this delivery? This job will be offered to another driver.
                        </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-4 py-4">
                        <div className="space-y-2">
                            <label className="text-sm font-medium">Reason (optional)</label>
                            <Textarea
                                placeholder="e.g., Too far, Vehicle issue, Already busy..."
                                value={rejectReason}
                                onChange={(e) => setRejectReason(e.target.value)}
                                className="rounded-sm"
                            />
                        </div>
                    </div>
                    <DialogFooter>
                        <Button variant="outline" onClick={() => setRejectDialogOpen(false)}>
                            Cancel
                        </Button>
                        <Button
                            variant="destructive"
                            onClick={rejectJob}
                            disabled={submitting}
                            data-testid="confirm-reject-btn"
                        >
                            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Reject Job'}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            {/* Bottom Navigation */}
            <nav className="fixed bottom-0 left-0 right-0 bg-card border-t p-2 flex justify-around">
                <Link to="/driver" className="flex flex-col items-center p-2 text-primary">
                    <Truck className="w-5 h-5" />
                    <span className="text-xs mt-1">Jobs</span>
                </Link>
                <Link to="/driver/onboarding" className="flex flex-col items-center p-2 text-muted-foreground">
                    <Package className="w-5 h-5" />
                    <span className="text-xs mt-1">My Vehicle</span>
                </Link>
                <Link to="/wallet" className="flex flex-col items-center p-2 text-muted-foreground">
                    <DollarSign className="w-5 h-5" />
                    <span className="text-xs mt-1">Earnings</span>
                </Link>
            </nav>
        </div>
    );
}
