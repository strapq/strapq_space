import { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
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
    ChevronRight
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

export default function DriverAppPage() {
    const { user, logout } = useAuth();
    const [activeJobs, setActiveJobs] = useState([]);
    const [selectedJob, setSelectedJob] = useState(null);
    const [loading, setLoading] = useState(true);
    const [isTracking, setIsTracking] = useState(false);
    const [currentLocation, setCurrentLocation] = useState(null);
    const [locationError, setLocationError] = useState(null);
    const [stats, setStats] = useState({ completed: 0, earnings: 0 });
    const watchIdRef = useRef(null);
    const updateIntervalRef = useRef(null);

    // Fetch driver's assigned jobs
    const fetchJobs = useCallback(async () => {
        try {
            const response = await axios.get(`${API}/driver/jobs`);
            setActiveJobs(response.data.jobs || []);
            setStats({
                completed: response.data.stats?.completed || 0,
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
        fetchJobs();
    }, [fetchJobs]);

    // Start location tracking
    const startTracking = useCallback(() => {
        if (!navigator.geolocation) {
            setLocationError('Geolocation is not supported by your browser');
            return;
        }

        setIsTracking(true);
        setLocationError(null);

        // Watch position
        watchIdRef.current = navigator.geolocation.watchPosition(
            (position) => {
                const loc = {
                    lat: position.coords.latitude,
                    lng: position.coords.longitude,
                    speed: position.coords.speed ? position.coords.speed * 3.6 : null, // Convert m/s to km/h
                    heading: position.coords.heading,
                    accuracy: position.coords.accuracy
                };
                setCurrentLocation(loc);
                setLocationError(null);
            },
            (error) => {
                console.error('Geolocation error:', error);
                setLocationError(error.message);
            },
            {
                enableHighAccuracy: true,
                timeout: 10000,
                maximumAge: 5000
            }
        );

        toast.success('Location tracking started');
    }, []);

    // Stop location tracking
    const stopTracking = useCallback(() => {
        if (watchIdRef.current) {
            navigator.geolocation.clearWatch(watchIdRef.current);
            watchIdRef.current = null;
        }
        if (updateIntervalRef.current) {
            clearInterval(updateIntervalRef.current);
            updateIntervalRef.current = null;
        }
        setIsTracking(false);
        toast.info('Location tracking stopped');
    }, []);

    // Send location update to server
    const sendLocationUpdate = useCallback(async (orderId) => {
        if (!currentLocation || !orderId) return;

        try {
            const response = await axios.put(`${API}/orders/${orderId}/location`, {
                lat: currentLocation.lat,
                lng: currentLocation.lng,
                speed: currentLocation.speed,
                heading: currentLocation.heading
            });
            console.log('Location updated:', response.data);
        } catch (error) {
            console.error('Failed to update location:', error);
        }
    }, [currentLocation]);

    // Auto-send location updates when tracking active job
    useEffect(() => {
        if (isTracking && selectedJob && currentLocation) {
            // Send immediately
            sendLocationUpdate(selectedJob.id);
            
            // Then send every 60 seconds
            updateIntervalRef.current = setInterval(() => {
                sendLocationUpdate(selectedJob.id);
            }, 60000);

            return () => {
                if (updateIntervalRef.current) {
                    clearInterval(updateIntervalRef.current);
                }
            };
        }
    }, [isTracking, selectedJob, currentLocation, sendLocationUpdate]);

    // Update order status
    const updateOrderStatus = async (orderId, newStatus) => {
        try {
            await axios.put(`${API}/orders/${orderId}/status?new_status=${newStatus}`);
            toast.success(`Order marked as ${newStatus}`);
            fetchJobs();
            
            if (newStatus === 'delivered') {
                stopTracking();
                setSelectedJob(null);
            }
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to update status');
        }
    };

    // Cleanup on unmount
    useEffect(() => {
        return () => {
            if (watchIdRef.current) {
                navigator.geolocation.clearWatch(watchIdRef.current);
            }
            if (updateIntervalRef.current) {
                clearInterval(updateIntervalRef.current);
            }
        };
    }, []);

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
                            <div className="text-sm opacity-80">{user?.full_name}</div>
                        </div>
                    </div>
                    <Button 
                        variant="ghost" 
                        size="icon"
                        onClick={logout}
                        className="text-white hover:bg-white/20"
                    >
                        <LogOut className="w-5 h-5" />
                    </Button>
                </div>
            </header>

            {/* Stats Cards */}
            <div className="p-4 grid grid-cols-2 gap-4">
                <Card className="rounded-sm">
                    <CardContent className="p-4 text-center">
                        <DollarSign className="w-6 h-6 mx-auto text-emerald-600 mb-2" />
                        <div className="font-heading font-bold text-xl">{formatNaira(stats.earnings)}</div>
                        <div className="text-xs text-muted-foreground">Today's Earnings</div>
                    </CardContent>
                </Card>
                <Card className="rounded-sm">
                    <CardContent className="p-4 text-center">
                        <CheckCircle2 className="w-6 h-6 mx-auto text-blue-600 mb-2" />
                        <div className="font-heading font-bold text-xl">{stats.completed}</div>
                        <div className="text-xs text-muted-foreground">Completed</div>
                    </CardContent>
                </Card>
            </div>

            {/* Location Tracking Toggle */}
            <div className="px-4 mb-4">
                <Card className="rounded-sm">
                    <CardContent className="p-4">
                        <div className="flex items-center justify-between">
                            <div className="flex items-center gap-3">
                                <div className={`w-10 h-10 rounded-full flex items-center justify-center ${isTracking ? 'bg-green-100' : 'bg-slate-100'}`}>
                                    <Navigation className={`w-5 h-5 ${isTracking ? 'text-green-600 animate-pulse' : 'text-slate-500'}`} />
                                </div>
                                <div>
                                    <div className="font-medium">Location Sharing</div>
                                    <div className="text-sm text-muted-foreground">
                                        {isTracking ? 'Active - Sharing location' : 'Inactive'}
                                    </div>
                                </div>
                            </div>
                            <Switch 
                                checked={isTracking}
                                onCheckedChange={(checked) => checked ? startTracking() : stopTracking()}
                                data-testid="tracking-toggle"
                            />
                        </div>
                        {locationError && (
                            <div className="mt-3 text-sm text-red-600 flex items-center gap-2">
                                <AlertCircle className="w-4 h-4" />
                                {locationError}
                            </div>
                        )}
                        {currentLocation && isTracking && (
                            <div className="mt-3 text-xs text-muted-foreground bg-secondary p-2 rounded">
                                📍 {currentLocation.lat.toFixed(4)}, {currentLocation.lng.toFixed(4)}
                                {currentLocation.speed && ` • ${currentLocation.speed.toFixed(0)} km/h`}
                            </div>
                        )}
                    </CardContent>
                </Card>
            </div>

            {/* Active Job Detail */}
            {selectedJob && (
                <div className="px-4 mb-4">
                    <Card className="rounded-sm border-primary">
                        <CardHeader className="pb-2">
                            <div className="flex items-center justify-between">
                                <CardTitle className="text-lg">Active Job</CardTitle>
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
                                    <div key={i} className="text-sm">
                                        {item.quantity} {item.unit} {item.name}
                                        {item.requires_refrigeration && ' 🧊'}
                                    </div>
                                ))}
                            </div>

                            {/* Earnings */}
                            <div className="flex justify-between items-center py-2 border-t">
                                <span className="text-muted-foreground">Earnings</span>
                                <span className="font-heading font-bold text-lg text-emerald-600">
                                    {formatNaira(selectedJob.total_price * 0.85)}
                                </span>
                            </div>

                            {/* Action Buttons */}
                            <div className="grid grid-cols-2 gap-3">
                                {selectedJob.status === 'matched' && (
                                    <Button 
                                        className="col-span-2 rounded-sm bg-blue-600 hover:bg-blue-700"
                                        onClick={() => {
                                            updateOrderStatus(selectedJob.id, 'in_transit');
                                            startTracking();
                                        }}
                                        data-testid="start-delivery-btn"
                                    >
                                        <Play className="w-4 h-4 mr-2" />
                                        Start Delivery
                                    </Button>
                                )}
                                {selectedJob.status === 'in_transit' && (
                                    <>
                                        <Button 
                                            variant="outline"
                                            className="rounded-sm"
                                            onClick={() => sendLocationUpdate(selectedJob.id)}
                                        >
                                            <RefreshCw className="w-4 h-4 mr-2" />
                                            Update Location
                                        </Button>
                                        <Button 
                                            className="rounded-sm bg-green-600 hover:bg-green-700"
                                            onClick={() => updateOrderStatus(selectedJob.id, 'delivered')}
                                            data-testid="complete-delivery-btn"
                                        >
                                            <CheckCircle2 className="w-4 h-4 mr-2" />
                                            Complete
                                        </Button>
                                    </>
                                )}
                            </div>

                            {/* Navigation Button */}
                            {selectedJob.delivery_location && (
                                <a 
                                    href={`https://www.google.com/maps/dir/?api=1&destination=${selectedJob.delivery_location.lat},${selectedJob.delivery_location.lng}`}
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
                </div>
            )}

            {/* Jobs List */}
            <div className="px-4">
                <div className="flex items-center justify-between mb-3">
                    <h2 className="font-heading font-bold text-lg">Your Jobs</h2>
                    <Button variant="ghost" size="sm" onClick={fetchJobs}>
                        <RefreshCw className="w-4 h-4" />
                    </Button>
                </div>

                {activeJobs.length === 0 ? (
                    <Card className="rounded-sm">
                        <CardContent className="py-12 text-center">
                            <Package className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                            <h3 className="font-medium mb-2">No Active Jobs</h3>
                            <p className="text-sm text-muted-foreground">
                                New jobs will appear here when assigned to your assets.
                            </p>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="space-y-3">
                        {activeJobs.map((job) => (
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
                                    <div className="flex items-center justify-between mt-3 pt-3 border-t">
                                        <span className="text-sm text-muted-foreground">
                                            {job.items.length} item(s)
                                        </span>
                                        <span className="font-semibold text-emerald-600">
                                            {formatNaira(job.total_price * 0.85)}
                                        </span>
                                    </div>
                                </CardContent>
                            </Card>
                        ))}
                    </div>
                )}
            </div>

            {/* Bottom Navigation */}
            <nav className="fixed bottom-0 left-0 right-0 bg-card border-t p-2 flex justify-around">
                <Link to="/driver" className="flex flex-col items-center p-2 text-primary">
                    <Truck className="w-5 h-5" />
                    <span className="text-xs mt-1">Jobs</span>
                </Link>
                <Link to="/assets" className="flex flex-col items-center p-2 text-muted-foreground">
                    <Package className="w-5 h-5" />
                    <span className="text-xs mt-1">Assets</span>
                </Link>
                <Link to="/dashboard" className="flex flex-col items-center p-2 text-muted-foreground">
                    <DollarSign className="w-5 h-5" />
                    <span className="text-xs mt-1">Earnings</span>
                </Link>
            </nav>
        </div>
    );
}
