import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
    Calendar, MapPin, Clock, Truck, Package, Search,
    ArrowRight, ChevronDown, Loader2, X, Star, Building2, Wallet, ShieldCheck
} from 'lucide-react';
import axios from 'axios';
import { loginTo } from '@/lib/nextPath';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const DAYS_MAP = { 1: 'Mon', 2: 'Tue', 3: 'Wed', 4: 'Thu', 5: 'Fri', 6: 'Sat', 7: 'Sun' };

// Logged-out visitors get a light header instead of the dashboard chrome
function PublicShell({ children }) {
    return (
        <div className="min-h-screen bg-background">
            <nav className="sticky top-0 z-40 bg-background/80 backdrop-blur-sm border-b">
                <div className="max-w-5xl mx-auto px-4 py-3 flex items-center justify-between">
                    <Link to="/" className="flex items-center gap-2">
                        <div className="w-8 h-8 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-4 h-4 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-lg">strapQ</span>
                    </Link>
                    <div className="flex items-center gap-2">
                        <Link to={loginTo('/schedules')}><Button size="sm" variant="ghost">Sign in</Button></Link>
                        <Link to="/register"><Button size="sm">Join strapQ</Button></Link>
                    </div>
                </div>
            </nav>
            {children}
        </div>
    );
}

export default function SchedulesPage() {
    const { user, refreshUser } = useAuth();
    const navigate = useNavigate();
    const Shell = user ? DashboardLayout : PublicShell;
    const [schedules, setSchedules] = useState([]);
    const [myBookings, setMyBookings] = useState([]);
    const [loading, setLoading] = useState(true);
    const [tab, setTab] = useState('browse'); // browse | bookings
    const [filters, setFilters] = useState({ origin: '', destination: '', date: '' });
    const [bookingModal, setBookingModal] = useState(null);
    const [bookingForm, setBookingForm] = useState({
        departure_date: '',
        slots_booked: 1,
        package_description: '',
        recipient_name: '',
        recipient_phone: '',
        pickup_address: '',
    });
    const [bookingLoading, setBookingLoading] = useState(false);

    const fetchSchedules = useCallback(async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams();
            if (filters.origin) params.append('origin', filters.origin);
            if (filters.destination) params.append('destination', filters.destination);
            if (filters.date) params.append('date', filters.date);
            
            const res = await axios.get(`${API}/schedules?${params.toString()}`);
            setSchedules(res.data.schedules || []);
        } catch (error) {
            toast.error('Failed to load schedules');
        } finally {
            setLoading(false);
        }
    }, [filters]);

    const fetchBookings = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/schedule-bookings/my`);
            setMyBookings(res.data.bookings || []);
        } catch (error) {
            // Silent fail for bookings
        }
    }, []);

    useEffect(() => {
        fetchSchedules();
        if (user) fetchBookings();
    }, [fetchSchedules, fetchBookings, user]);

    const handleBook = async () => {
        if (!bookingForm.departure_date) {
            toast.error('Please select a departure date');
            return;
        }

        setBookingLoading(true);
        try {
            const res = await axios.post(`${API}/schedules/${bookingModal.id}/book`, bookingForm);
            toast.success(`Booked! ${formatPrice(res.data.booking?.total_price)} paid from your wallet`, {
                description: 'Held safely until the carrier delivers.',
            });
            setBookingModal(null);
            setBookingForm({
                departure_date: '',
                slots_booked: 1,
                package_description: '',
                recipient_name: '',
                recipient_phone: '',
                pickup_address: '',
            });
            fetchBookings();
            fetchSchedules();
            refreshUser?.();
        } catch (error) {
            const detail = error.response?.data?.detail || 'Booking failed';
            if (error.response?.status === 402) {
                toast.error(detail, { action: { label: 'Top up', onClick: () => navigate('/wallet') } });
            } else {
                toast.error(detail);
            }
        } finally {
            setBookingLoading(false);
        }
    };

    const handleCancelBooking = async (bookingId) => {
        try {
            const res = await axios.put(`${API}/schedule-bookings/${bookingId}/cancel`);
            toast.success(res.data.refunded ? `Cancelled — ${formatPrice(res.data.refunded)} refunded to your wallet` : 'Booking cancelled');
            fetchBookings();
            refreshUser?.();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Cancel failed');
        }
    };

    const formatPrice = (price) => `₦${(price || 0).toLocaleString()}`;

    return (
        <Shell>
            <div className="max-w-5xl mx-auto py-6 px-4">
                {/* Header */}
                <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 mb-8">
                    <div>
                        <h1 className="font-heading font-bold text-3xl flex items-center gap-2">
                            <Calendar className="w-7 h-7 text-primary" />
                            Delivery Schedules
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            Browse and book scheduled deliveries from logistics providers
                        </p>
                    </div>
                </div>

                {/* Tabs */}
                <div className="flex gap-1 bg-muted p-1 rounded-lg mb-6 w-fit">
                    <button
                        onClick={() => setTab('browse')}
                        className={`px-4 py-2 rounded-md text-sm font-medium transition-all ${
                            tab === 'browse' ? 'bg-background shadow-sm text-foreground' : 'text-muted-foreground hover:text-foreground'
                        }`}
                    >
                        <Search className="w-4 h-4 inline mr-1.5" />
                        Browse Schedules
                    </button>
                    {user && (
                    <button
                        onClick={() => setTab('bookings')}
                        className={`px-4 py-2 rounded-md text-sm font-medium transition-all ${
                            tab === 'bookings' ? 'bg-background shadow-sm text-foreground' : 'text-muted-foreground hover:text-foreground'
                        }`}
                    >
                        <Package className="w-4 h-4 inline mr-1.5" />
                        My Bookings
                        {myBookings.length > 0 && (
                            <Badge className="ml-1.5 text-[10px]" variant="secondary">{myBookings.length}</Badge>
                        )}
                    </button>
                    )}
                </div>

                {/* Browse Tab */}
                {tab === 'browse' && (
                    <>
                        {/* Search Filters */}
                        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 mb-6 p-4 bg-muted/30 rounded-xl border">
                            <div className="space-y-1">
                                <Label className="text-xs">From City</Label>
                                <Input
                                    placeholder="e.g. Lagos"
                                    value={filters.origin}
                                    onChange={(e) => setFilters({ ...filters, origin: e.target.value })}
                                    className="h-10 rounded-sm"
                                />
                            </div>
                            <div className="space-y-1">
                                <Label className="text-xs">To City</Label>
                                <Input
                                    placeholder="e.g. Ibadan"
                                    value={filters.destination}
                                    onChange={(e) => setFilters({ ...filters, destination: e.target.value })}
                                    className="h-10 rounded-sm"
                                />
                            </div>
                            <div className="space-y-1">
                                <Label className="text-xs">Date</Label>
                                <Input
                                    type="date"
                                    value={filters.date}
                                    onChange={(e) => setFilters({ ...filters, date: e.target.value })}
                                    className="h-10 rounded-sm"
                                />
                            </div>
                            <div className="flex items-end">
                                <Button onClick={fetchSchedules} className="w-full h-10">
                                    <Search className="w-4 h-4 mr-1.5" />
                                    Search
                                </Button>
                            </div>
                        </div>

                        {/* Schedule Cards */}
                        {loading ? (
                            <div className="flex items-center justify-center py-16">
                                <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
                            </div>
                        ) : schedules.length === 0 ? (
                            <div className="text-center py-16 text-muted-foreground">
                                <Calendar className="w-12 h-12 mx-auto mb-4 opacity-30" />
                                <p className="font-medium">No schedules found</p>
                                <p className="text-sm mt-1">Try adjusting your search filters</p>
                            </div>
                        ) : (
                            <div className="space-y-4">
                                {schedules.map((schedule) => (
                                    <div key={schedule.id} className="bg-background border rounded-xl p-5 hover:shadow-md transition-shadow">
                                        <div className="flex flex-col sm:flex-row justify-between gap-4">
                                            <div className="flex-1">
                                                <div className="flex items-center gap-2 mb-2">
                                                    <h3 className="font-semibold text-lg">{schedule.route_name}</h3>
                                                    {schedule.vehicle_type && (
                                                        <Badge variant="outline" className="text-xs">{schedule.vehicle_type}</Badge>
                                                    )}
                                                </div>

                                                <div className="flex items-center gap-2 text-sm text-muted-foreground mb-3">
                                                    <MapPin className="w-4 h-4 text-green-500" />
                                                    <span>{schedule.origin_city}, {schedule.origin_state}</span>
                                                    <ArrowRight className="w-3 h-3" />
                                                    <MapPin className="w-4 h-4 text-red-500" />
                                                    <span>{schedule.destination_city}, {schedule.destination_state}</span>
                                                </div>

                                                <div className="flex flex-wrap items-center gap-4 text-sm">
                                                    <span className="flex items-center gap-1">
                                                        <Clock className="w-4 h-4 text-muted-foreground" />
                                                        Departs {schedule.departure_time}
                                                        {schedule.estimated_arrival && ` → Arrives ${schedule.estimated_arrival}`}
                                                    </span>
                                                    {schedule.schedule_type === 'recurring' && schedule.days_of_week?.length > 0 && (
                                                        <span className="flex items-center gap-1">
                                                            <Calendar className="w-4 h-4 text-muted-foreground" />
                                                            {schedule.days_of_week.map(d => DAYS_MAP[d]).join(', ')}
                                                        </span>
                                                    )}
                                                    {schedule.schedule_type === 'one_time' && schedule.one_time_date && (
                                                        <span className="flex items-center gap-1">
                                                            <Calendar className="w-4 h-4 text-muted-foreground" />
                                                            {schedule.one_time_date}
                                                        </span>
                                                    )}
                                                    {schedule.next_departure && (
                                                        <span className="flex items-center gap-1 text-emerald-700 font-medium">
                                                            Next: {new Date(`${schedule.next_departure}T00:00:00`).toLocaleDateString('en-NG', { weekday: 'short', day: 'numeric', month: 'short' })}
                                                        </span>
                                                    )}
                                                </div>

                                                {schedule.provider_name && (
                                                    <div className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
                                                        <Building2 className="w-3 h-3" />
                                                        <span>by </span>
                                                        {schedule.provider_slug ? (
                                                            <Link to={`/biz/${schedule.provider_slug}`} className="text-primary hover:underline font-medium">
                                                                {schedule.provider_name}
                                                            </Link>
                                                        ) : (
                                                            <span className="font-medium">{schedule.provider_name}</span>
                                                        )}
                                                    </div>
                                                )}
                                            </div>

                                            <div className="flex flex-col items-end justify-between min-w-[140px]">
                                                <div className="text-right">
                                                    <p className="text-2xl font-bold text-primary">
                                                        {formatPrice(schedule.price_per_slot)}
                                                    </p>
                                                    <p className="text-xs text-muted-foreground">per slot</p>
                                                </div>
                                                <div className="text-right mt-2">
                                                    <p className="text-sm text-muted-foreground">
                                                        {schedule.total_slots} total slots
                                                        {schedule.available_slots !== undefined && (
                                                            <span className={`ml-1 font-medium ${schedule.available_slots > 0 ? 'text-green-600' : 'text-red-600'}`}>
                                                                ({schedule.available_slots > 0 ? `${schedule.available_slots} left` : 'full'})
                                                            </span>
                                                        )}
                                                    </p>
                                                    <Button
                                                        size="sm"
                                                        className="mt-2"
                                                        disabled={schedule.available_slots === 0}
                                                        onClick={() => {
                                                            if (!user) { navigate(loginTo('/schedules')); return; }
                                                            setBookingModal(schedule);
                                                            setBookingForm({ ...bookingForm, departure_date: filters.date || schedule.next_departure || '' });
                                                        }}
                                                    >
                                                        {user ? 'Book Now' : 'Sign in to book'}
                                                    </Button>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </>
                )}

                {/* My Bookings Tab */}
                {tab === 'bookings' && (
                    <div className="space-y-4">
                        {myBookings.length === 0 ? (
                            <div className="text-center py-16 text-muted-foreground">
                                <Package className="w-12 h-12 mx-auto mb-4 opacity-30" />
                                <p className="font-medium">No bookings yet</p>
                                <p className="text-sm mt-1">Browse schedules and book your first delivery</p>
                                <Button className="mt-4" onClick={() => setTab('browse')}>
                                    <Search className="w-4 h-4 mr-2" />
                                    Browse Schedules
                                </Button>
                            </div>
                        ) : (
                            myBookings.map((booking) => (
                                <div key={booking.id} className="bg-background border rounded-xl p-5">
                                    <div className="flex justify-between items-start">
                                        <div>
                                            <h3 className="font-semibold">{booking.route_name}</h3>
                                            <div className="flex items-center gap-2 text-sm text-muted-foreground mt-1">
                                                <MapPin className="w-3 h-3" />
                                                {booking.origin_city} → {booking.destination_city}
                                            </div>
                                            <div className="flex items-center gap-4 text-sm mt-2">
                                                <span className="flex items-center gap-1">
                                                    <Calendar className="w-3 h-3" />
                                                    {booking.departure_date}
                                                </span>
                                                <span className="flex items-center gap-1">
                                                    <Clock className="w-3 h-3" />
                                                    {booking.departure_time}
                                                </span>
                                                <span>{booking.slots_booked} slot(s)</span>
                                            </div>
                                            {booking.package_description && (
                                                <p className="text-xs text-muted-foreground mt-2">
                                                    📦 {booking.package_description}
                                                </p>
                                            )}
                                        </div>
                                        <div className="text-right">
                                            <Badge variant={booking.status === 'confirmed' ? 'default' : 'secondary'}
                                                className={booking.status === 'completed' ? 'bg-emerald-100 text-emerald-800' : ''}>
                                                {booking.status === 'completed' ? 'delivered' : booking.status}
                                            </Badge>
                                            <p className="text-lg font-bold mt-1">{formatPrice(booking.total_price)}</p>
                                            {booking.status === 'confirmed' && (
                                                <Button
                                                    size="sm"
                                                    variant="outline"
                                                    className="mt-2 text-red-600"
                                                    onClick={() => handleCancelBooking(booking.id)}
                                                >
                                                    Cancel
                                                </Button>
                                            )}
                                        </div>
                                    </div>
                                </div>
                            ))
                        )}
                    </div>
                )}

                {/* Booking Modal */}
                {bookingModal && (
                    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
                        <div className="bg-background rounded-xl max-w-md w-full p-6 shadow-2xl max-h-[90vh] overflow-y-auto">
                            <div className="flex justify-between items-center mb-4">
                                <h2 className="font-heading font-bold text-xl">Book Delivery</h2>
                                <button onClick={() => setBookingModal(null)} className="p-1 hover:bg-muted rounded">
                                    <X className="w-5 h-5" />
                                </button>
                            </div>

                            <div className="bg-muted/50 rounded-lg p-3 mb-4">
                                <p className="font-semibold text-sm">{bookingModal.route_name}</p>
                                <p className="text-xs text-muted-foreground">
                                    {bookingModal.origin_city} → {bookingModal.destination_city} • {formatPrice(bookingModal.price_per_slot)}/slot
                                </p>
                            </div>

                            <div className="space-y-4">
                                <div className="space-y-2">
                                    <Label>Departure Date *</Label>
                                    <Input
                                        type="date"
                                        value={bookingForm.departure_date}
                                        onChange={(e) => setBookingForm({ ...bookingForm, departure_date: e.target.value })}
                                        className="h-10"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label>Number of Slots</Label>
                                    <Input
                                        type="number"
                                        min="1"
                                        value={bookingForm.slots_booked}
                                        onChange={(e) => setBookingForm({ ...bookingForm, slots_booked: parseInt(e.target.value) || 1 })}
                                        className="h-10"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label>Package Description</Label>
                                    <Input
                                        placeholder="What are you sending?"
                                        value={bookingForm.package_description}
                                        onChange={(e) => setBookingForm({ ...bookingForm, package_description: e.target.value })}
                                        className="h-10"
                                    />
                                </div>
                                <div className="grid grid-cols-2 gap-3">
                                    <div className="space-y-2">
                                        <Label>Recipient Name</Label>
                                        <Input
                                            placeholder="Receiver"
                                            value={bookingForm.recipient_name}
                                            onChange={(e) => setBookingForm({ ...bookingForm, recipient_name: e.target.value })}
                                            className="h-10"
                                        />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Recipient Phone</Label>
                                        <Input
                                            placeholder="+234..."
                                            value={bookingForm.recipient_phone}
                                            onChange={(e) => setBookingForm({ ...bookingForm, recipient_phone: e.target.value })}
                                            className="h-10"
                                        />
                                    </div>
                                </div>
                                <div className="space-y-2">
                                    <Label>Pickup Address</Label>
                                    <Input
                                        placeholder="Where to pick up the package"
                                        value={bookingForm.pickup_address}
                                        onChange={(e) => setBookingForm({ ...bookingForm, pickup_address: e.target.value })}
                                        className="h-10"
                                    />
                                </div>

                                <div className="bg-primary/5 rounded-lg p-3 border border-primary/20">
                                    <div className="flex items-center justify-between">
                                        <p className="text-sm font-medium">
                                            Total: {formatPrice(bookingForm.slots_booked * bookingModal.price_per_slot)}
                                        </p>
                                        {user?.wallet_balance !== undefined && (
                                            <span className={`text-xs flex items-center gap-1 ${
                                                (user.wallet_balance || 0) < bookingForm.slots_booked * bookingModal.price_per_slot ? 'text-red-600' : 'text-muted-foreground'
                                            }`}>
                                                <Wallet className="w-3 h-3" /> {formatPrice(user.wallet_balance)}
                                            </span>
                                        )}
                                    </div>
                                    <p className="text-xs text-muted-foreground">
                                        {bookingForm.slots_booked} slot(s) × {formatPrice(bookingModal.price_per_slot)}
                                    </p>
                                    <p className="text-xs text-muted-foreground mt-2 flex items-start gap-1.5">
                                        <ShieldCheck className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-px" />
                                        Paid from your wallet and held until delivered. Full refund if you cancel before departure.
                                    </p>
                                </div>

                                <Button
                                    className="w-full"
                                    onClick={handleBook}
                                    disabled={bookingLoading}
                                >
                                    {bookingLoading ? (
                                        <Loader2 className="w-5 h-5 animate-spin" />
                                    ) : (
                                        <>Confirm Booking</>
                                    )}
                                </Button>
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </Shell>
    );
}
