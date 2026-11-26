import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
    Calendar, MapPin, Clock, Truck, Plus, Loader2,
    ArrowRight, Edit, Trash2, X, Users, ToggleLeft, ToggleRight, ClipboardList, Phone, CheckCircle2
} from 'lucide-react';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const DAYS = [
    { value: 1, label: 'Mon' },
    { value: 2, label: 'Tue' },
    { value: 3, label: 'Wed' },
    { value: 4, label: 'Thu' },
    { value: 5, label: 'Fri' },
    { value: 6, label: 'Sat' },
    { value: 7, label: 'Sun' },
];

const VEHICLE_TYPES = ['truck', 'van', 'bus', 'car', 'motorcycle', 'tricycle', 'minivan'];

const emptyForm = {
    route_name: '',
    origin_city: '',
    origin_state: '',
    origin_address: '',
    destination_city: '',
    destination_state: '',
    destination_address: '',
    schedule_type: 'recurring',
    departure_time: '08:00',
    estimated_arrival: '',
    days_of_week: [],
    one_time_date: '',
    total_slots: 20,
    price_per_slot: 0,
    vehicle_type: '',
};

export default function ManageSchedulesPage() {
    const { user } = useAuth();
    const [schedules, setSchedules] = useState([]);
    const [loading, setLoading] = useState(true);
    const [showForm, setShowForm] = useState(false);
    const [editingId, setEditingId] = useState(null);
    const [formData, setFormData] = useState(emptyForm);
    const [saving, setSaving] = useState(false);

    const fetchSchedules = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/schedules/my`);
            setSchedules(res.data.schedules || []);
        } catch (error) {
            toast.error('Failed to load schedules');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { fetchSchedules(); }, [fetchSchedules]);

    const handleChange = (e) => {
        const { name, value, type } = e.target;
        setFormData({ ...formData, [name]: type === 'number' ? parseFloat(value) || 0 : value });
    };

    const toggleDay = (dayValue) => {
        const current = formData.days_of_week || [];
        if (current.includes(dayValue)) {
            setFormData({ ...formData, days_of_week: current.filter(d => d !== dayValue) });
        } else {
            setFormData({ ...formData, days_of_week: [...current, dayValue].sort() });
        }
    };

    const handleSubmit = async () => {
        if (!formData.route_name || !formData.origin_city || !formData.destination_city || !formData.departure_time) {
            toast.error('Please fill in route name, cities, and departure time');
            return;
        }

        setSaving(true);
        try {
            if (editingId) {
                await axios.put(`${API}/schedules/${editingId}`, formData);
                toast.success('Schedule updated');
            } else {
                await axios.post(`${API}/schedules`, formData);
                toast.success('Schedule created');
            }
            setShowForm(false);
            setEditingId(null);
            setFormData(emptyForm);
            fetchSchedules();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to save schedule');
        } finally {
            setSaving(false);
        }
    };

    const handleEdit = (schedule) => {
        setFormData({
            route_name: schedule.route_name,
            origin_city: schedule.origin_city,
            origin_state: schedule.origin_state,
            origin_address: schedule.origin_address || '',
            destination_city: schedule.destination_city,
            destination_state: schedule.destination_state,
            destination_address: schedule.destination_address || '',
            schedule_type: schedule.schedule_type,
            departure_time: schedule.departure_time,
            estimated_arrival: schedule.estimated_arrival || '',
            days_of_week: schedule.days_of_week || [],
            one_time_date: schedule.one_time_date || '',
            total_slots: schedule.total_slots,
            price_per_slot: schedule.price_per_slot,
            vehicle_type: schedule.vehicle_type || '',
        });
        setEditingId(schedule.id);
        setShowForm(true);
    };

    const handleDeactivate = async (id) => {
        if (!window.confirm('Deactivate this schedule? Upcoming bookings will be refunded.')) return;
        try {
            const res = await axios.delete(`${API}/schedules/${id}`);
            const n = res.data.refunded_bookings || 0;
            toast.success(n ? `Schedule deactivated — ${n} booking(s) refunded` : 'Schedule deactivated');
            fetchSchedules();
        } catch (error) {
            toast.error('Failed to deactivate schedule');
        }
    };

    // ── Bookings manifest ──
    const [manifest, setManifest] = useState(null); // { schedule, bookings, loading }
    const [actingId, setActingId] = useState(null);

    const openManifest = async (schedule) => {
        setManifest({ schedule, bookings: [], loading: true });
        try {
            const res = await axios.get(`${API}/schedules/${schedule.id}/bookings`);
            setManifest({ schedule, bookings: res.data.bookings || [], loading: false });
        } catch (error) {
            toast.error('Failed to load bookings');
            setManifest(null);
        }
    };

    const actOnBooking = async (bookingId, action) => {
        if (action === 'reject' && !window.confirm('Decline this booking? The customer is refunded in full.')) return;
        setActingId(bookingId);
        try {
            const res = await axios.put(`${API}/schedule-bookings/${bookingId}/${action}`);
            toast.success(action === 'complete'
                ? `Delivered — ${formatPrice(res.data.payout)} added to your wallet`
                : `Declined — ${formatPrice(res.data.refunded)} refunded to the customer`);
            openManifest(manifest.schedule);
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Action failed');
        } finally {
            setActingId(null);
        }
    };

    const formatPrice = (price) => `₦${(price || 0).toLocaleString()}`;
    const DAYS_MAP = { 1: 'Mon', 2: 'Tue', 3: 'Wed', 4: 'Thu', 5: 'Fri', 6: 'Sat', 7: 'Sun' };

    return (
        <DashboardLayout>
            <div className="max-w-5xl mx-auto py-6 px-4">
                {/* Header */}
                <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 mb-8">
                    <div>
                        <h1 className="font-heading font-bold text-3xl flex items-center gap-2">
                            <Calendar className="w-7 h-7 text-emerald-600" />
                            My Delivery Schedules
                        </h1>
                        <p className="text-muted-foreground mt-1">
                            Create and manage scheduled delivery routes for customers to book
                        </p>
                    </div>
                    <Button
                        onClick={() => {
                            setFormData(emptyForm);
                            setEditingId(null);
                            setShowForm(true);
                        }}
                        className="bg-gradient-to-r from-emerald-500 to-emerald-700"
                    >
                        <Plus className="w-4 h-4 mr-2" />
                        New Schedule
                    </Button>
                </div>

                {/* Schedule List */}
                {loading ? (
                    <div className="flex items-center justify-center py-16">
                        <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
                    </div>
                ) : schedules.length === 0 ? (
                    <div className="text-center py-16 text-muted-foreground border-2 border-dashed rounded-xl">
                        <Calendar className="w-12 h-12 mx-auto mb-4 opacity-30" />
                        <p className="font-medium text-lg">No schedules yet</p>
                        <p className="text-sm mt-1 mb-4">Create your first delivery schedule to let customers book slots</p>
                        <Button onClick={() => setShowForm(true)}>
                            <Plus className="w-4 h-4 mr-2" />
                            Create Schedule
                        </Button>
                    </div>
                ) : (
                    <div className="space-y-4">
                        {schedules.map((s) => (
                            <div key={s.id} className={`bg-background border rounded-xl p-5 transition-all ${!s.is_active ? 'opacity-50' : ''}`}>
                                <div className="flex flex-col sm:flex-row justify-between gap-4">
                                    <div className="flex-1">
                                        <div className="flex items-center gap-2 mb-2">
                                            <h3 className="font-semibold text-lg">{s.route_name}</h3>
                                            <Badge variant={s.is_active ? 'default' : 'secondary'}>
                                                {s.is_active ? 'Active' : 'Inactive'}
                                            </Badge>
                                            {s.vehicle_type && <Badge variant="outline">{s.vehicle_type}</Badge>}
                                        </div>

                                        <div className="flex items-center gap-2 text-sm text-muted-foreground mb-2">
                                            <MapPin className="w-4 h-4 text-green-500" />
                                            {s.origin_city}, {s.origin_state}
                                            <ArrowRight className="w-3 h-3" />
                                            <MapPin className="w-4 h-4 text-red-500" />
                                            {s.destination_city}, {s.destination_state}
                                        </div>

                                        <div className="flex flex-wrap gap-3 text-sm">
                                            <span className="flex items-center gap-1">
                                                <Clock className="w-3 h-3" />
                                                {s.departure_time}
                                                {s.estimated_arrival && ` → ${s.estimated_arrival}`}
                                            </span>
                                            {s.schedule_type === 'recurring' && s.days_of_week?.length > 0 && (
                                                <span>{s.days_of_week.map(d => DAYS_MAP[d]).join(', ')}</span>
                                            )}
                                            <span className="flex items-center gap-1">
                                                <Users className="w-3 h-3" />
                                                {s.total_bookings || 0} bookings
                                            </span>
                                        </div>
                                    </div>

                                    <div className="flex flex-col items-end gap-2 min-w-[120px]">
                                        <div className="text-right">
                                            <p className="font-bold text-lg">{formatPrice(s.price_per_slot)}</p>
                                            <p className="text-xs text-muted-foreground">{s.total_slots} slots</p>
                                        </div>
                                        <div className="flex gap-2">
                                            <Button size="sm" variant="outline" onClick={() => openManifest(s)}>
                                                <ClipboardList className="w-3 h-3 mr-1" /> Bookings
                                            </Button>
                                            <Button size="sm" variant="outline" onClick={() => handleEdit(s)}>
                                                <Edit className="w-3 h-3 mr-1" /> Edit
                                            </Button>
                                            {s.is_active && (
                                                <Button size="sm" variant="outline" className="text-red-600" onClick={() => handleDeactivate(s.id)}>
                                                    <Trash2 className="w-3 h-3" />
                                                </Button>
                                            )}
                                        </div>
                                    </div>
                                </div>
                            </div>
                        ))}
                    </div>
                )}

                {/* Create/Edit Modal */}
                {showForm && (
                    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
                        <div className="bg-background rounded-xl max-w-lg w-full p-6 shadow-2xl max-h-[90vh] overflow-y-auto">
                            <div className="flex justify-between items-center mb-6">
                                <h2 className="font-heading font-bold text-xl">
                                    {editingId ? 'Edit Schedule' : 'New Delivery Schedule'}
                                </h2>
                                <button onClick={() => { setShowForm(false); setEditingId(null); }} className="p-1 hover:bg-muted rounded">
                                    <X className="w-5 h-5" />
                                </button>
                            </div>

                            <div className="space-y-4">
                                <div className="space-y-2">
                                    <Label>Route Name *</Label>
                                    <Input name="route_name" value={formData.route_name} onChange={handleChange} placeholder="e.g. Lagos → Ibadan Express" className="h-10" />
                                </div>

                                <div className="grid grid-cols-2 gap-3">
                                    <div className="space-y-2">
                                        <Label>Origin City *</Label>
                                        <Input name="origin_city" value={formData.origin_city} onChange={handleChange} placeholder="e.g. Lagos" className="h-10" />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Origin State *</Label>
                                        <Input name="origin_state" value={formData.origin_state} onChange={handleChange} placeholder="e.g. Lagos" className="h-10" />
                                    </div>
                                </div>

                                <div className="grid grid-cols-2 gap-3">
                                    <div className="space-y-2">
                                        <Label>Destination City *</Label>
                                        <Input name="destination_city" value={formData.destination_city} onChange={handleChange} placeholder="e.g. Ibadan" className="h-10" />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Destination State *</Label>
                                        <Input name="destination_state" value={formData.destination_state} onChange={handleChange} placeholder="e.g. Oyo" className="h-10" />
                                    </div>
                                </div>

                                <div className="space-y-2">
                                    <Label>Schedule Type</Label>
                                    <div className="flex gap-2">
                                        <button
                                            type="button"
                                            onClick={() => setFormData({ ...formData, schedule_type: 'recurring' })}
                                            className={`flex-1 p-2 rounded-md text-sm font-medium border-2 transition-all ${
                                                formData.schedule_type === 'recurring' ? 'border-primary bg-primary/5' : 'border-border'
                                            }`}
                                        >
                                            🔁 Recurring
                                        </button>
                                        <button
                                            type="button"
                                            onClick={() => setFormData({ ...formData, schedule_type: 'one_time' })}
                                            className={`flex-1 p-2 rounded-md text-sm font-medium border-2 transition-all ${
                                                formData.schedule_type === 'one_time' ? 'border-primary bg-primary/5' : 'border-border'
                                            }`}
                                        >
                                            📅 One-time
                                        </button>
                                    </div>
                                </div>

                                {formData.schedule_type === 'recurring' && (
                                    <div className="space-y-2">
                                        <Label>Days of Week</Label>
                                        <div className="flex gap-1.5 flex-wrap">
                                            {DAYS.map((day) => (
                                                <button
                                                    key={day.value}
                                                    type="button"
                                                    onClick={() => toggleDay(day.value)}
                                                    className={`w-10 h-10 rounded-lg text-xs font-semibold border-2 transition-all ${
                                                        (formData.days_of_week || []).includes(day.value)
                                                            ? 'border-primary bg-primary text-primary-foreground'
                                                            : 'border-border hover:border-primary/50'
                                                    }`}
                                                >
                                                    {day.label}
                                                </button>
                                            ))}
                                        </div>
                                    </div>
                                )}

                                {formData.schedule_type === 'one_time' && (
                                    <div className="space-y-2">
                                        <Label>Date</Label>
                                        <Input type="date" name="one_time_date" value={formData.one_time_date} onChange={handleChange} className="h-10" />
                                    </div>
                                )}

                                <div className="grid grid-cols-2 gap-3">
                                    <div className="space-y-2">
                                        <Label>Departure Time *</Label>
                                        <Input type="time" name="departure_time" value={formData.departure_time} onChange={handleChange} className="h-10" />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Estimated Arrival</Label>
                                        <Input type="time" name="estimated_arrival" value={formData.estimated_arrival} onChange={handleChange} className="h-10" />
                                    </div>
                                </div>

                                <div className="grid grid-cols-3 gap-3">
                                    <div className="space-y-2">
                                        <Label>Total Slots</Label>
                                        <Input type="number" name="total_slots" value={formData.total_slots} onChange={handleChange} className="h-10" min="1" />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Price / Slot (₦)</Label>
                                        <Input type="number" name="price_per_slot" value={formData.price_per_slot} onChange={handleChange} className="h-10" min="0" />
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Vehicle Type</Label>
                                        <select
                                            name="vehicle_type"
                                            value={formData.vehicle_type}
                                            onChange={handleChange}
                                            className="flex h-10 w-full rounded-sm border border-input bg-background px-3 py-2 text-sm"
                                        >
                                            <option value="">Any</option>
                                            {VEHICLE_TYPES.map(vt => (
                                                <option key={vt} value={vt}>{vt}</option>
                                            ))}
                                        </select>
                                    </div>
                                </div>

                                <Button onClick={handleSubmit} className="w-full" disabled={saving}>
                                    {saving ? <Loader2 className="w-5 h-5 animate-spin" /> : (editingId ? 'Update Schedule' : 'Create Schedule')}
                                </Button>
                            </div>
                        </div>
                    </div>
                )}

                {/* Bookings manifest */}
                {manifest && (
                    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4" onClick={() => setManifest(null)}>
                        <div className="bg-background rounded-xl max-w-lg w-full p-6 shadow-2xl max-h-[85vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
                            <div className="flex justify-between items-start mb-4">
                                <div>
                                    <h2 className="font-heading font-bold text-xl">Bookings</h2>
                                    <p className="text-sm text-muted-foreground">{manifest.schedule.route_name}</p>
                                </div>
                                <button onClick={() => setManifest(null)} className="p-1 hover:bg-muted rounded">
                                    <X className="w-5 h-5" />
                                </button>
                            </div>

                            {manifest.loading ? (
                                <div className="flex justify-center py-10"><Loader2 className="w-6 h-6 animate-spin text-muted-foreground" /></div>
                            ) : manifest.bookings.length === 0 ? (
                                <p className="text-center text-sm text-muted-foreground py-10">No bookings yet — they'll show up here.</p>
                            ) : (
                                <div className="space-y-3">
                                    {manifest.bookings.map((b) => (
                                        <div key={b.id} className={`border rounded-lg p-3 ${b.status === 'cancelled' ? 'opacity-50' : ''}`}>
                                            <div className="flex justify-between items-start gap-3">
                                                <div className="min-w-0">
                                                    <p className="font-medium truncate">{b.customer_name}</p>
                                                    <p className="text-xs text-muted-foreground flex items-center gap-2 flex-wrap">
                                                        <span className="flex items-center gap-1"><Calendar className="w-3 h-3" />{b.departure_date}</span>
                                                        <span>{b.slots_booked} slot(s)</span>
                                                        {b.customer_phone && (
                                                            <a href={`tel:${b.customer_phone}`} className="flex items-center gap-1 text-primary">
                                                                <Phone className="w-3 h-3" />{b.customer_phone}
                                                            </a>
                                                        )}
                                                    </p>
                                                    {b.package_description && <p className="text-xs mt-1">📦 {b.package_description}</p>}
                                                    {b.pickup_address && <p className="text-xs text-muted-foreground">Pickup: {b.pickup_address}</p>}
                                                    {b.recipient_name && (
                                                        <p className="text-xs text-muted-foreground">To: {b.recipient_name}{b.recipient_phone ? ` · ${b.recipient_phone}` : ''}</p>
                                                    )}
                                                </div>
                                                <div className="text-right shrink-0">
                                                    <p className="font-semibold">{formatPrice(b.total_price)}</p>
                                                    <Badge variant="secondary" className={b.status === 'completed' ? 'bg-emerald-100 text-emerald-800' : ''}>
                                                        {b.status === 'completed' ? 'delivered' : b.status}
                                                    </Badge>
                                                </div>
                                            </div>
                                            {b.status === 'confirmed' && (
                                                <div className="flex gap-2 mt-3">
                                                    <Button size="sm" className="flex-1 bg-emerald-600 hover:bg-emerald-700"
                                                        disabled={actingId === b.id}
                                                        onClick={() => actOnBooking(b.id, 'complete')}>
                                                        {actingId === b.id ? <Loader2 className="w-4 h-4 animate-spin" /> : <><CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Delivered</>}
                                                    </Button>
                                                    <Button size="sm" variant="outline" className="text-red-600"
                                                        disabled={actingId === b.id}
                                                        onClick={() => actOnBooking(b.id, 'reject')}>
                                                        Decline
                                                    </Button>
                                                </div>
                                            )}
                                        </div>
                                    ))}
                                    <p className="text-[11px] text-muted-foreground text-center pt-1">
                                        Payment is held by strapQ and released to your wallet (less 2%) when you mark it delivered.
                                    </p>
                                </div>
                            )}
                        </div>
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
