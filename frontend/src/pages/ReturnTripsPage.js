import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { ItemPhotoInput } from '@/components/orders/ItemPhotoInput';
import { RecipientSection } from '@/components/orders/RecipientSection';
import { NIGERIAN_STATES } from '@/lib/nigeria';
import { apiError } from '@/lib/apiError';
import { toast } from 'sonner';
import { Route, Truck, Star, Calendar, ArrowRight, Plus, Trash2, Loader2, ShieldCheck } from 'lucide-react';
import { UpfrontBadge } from '@/components/UpfrontSlider';
import { VehicleDetails } from '@/components/VehicleDetails';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const naira = (n) => `₦${Math.round(Number(n) || 0).toLocaleString()}`;
const SIZES = [
    { value: '', label: 'Fits easily' }, { value: 'medium', label: 'Car-boot size' },
    { value: 'large', label: 'Van load' }, { value: 'x_large', label: 'Truck load (6 wheels)' },
];
const blankLoc = (city = '', state = '') => ({ address: '', landmark: '', city, state, country: 'Nigeria', lat: null, lng: null });
const newItem = () => ({ name: '', quantity: 1, unit: 'carton', image_url: null, requires_refrigeration: false });

// Street + landmark in one line so the driver always sees the landmark (same as New Delivery)
const fmtLoc = (loc) => {
    const a = (loc.address || '').trim();
    const l = (loc.landmark || '').trim();
    return { ...loc, address: a && l ? `${a} (Landmark: ${l})` : (a || (l ? `Near ${l}` : '')), landmark: l || null, country: 'Nigeria' };
};

function AddressFields({ label, loc, onChange }) {
    const set = (k, v) => onChange({ ...loc, [k]: v, lat: null, lng: null });
    return (
        <div className="space-y-2">
            <Label className="font-semibold">{label}</Label>
            <Input placeholder="Street address *" value={loc.address} onChange={(e) => set('address', e.target.value)} className="rounded-sm" />
            <Input placeholder="Landmark (optional, recommended)" value={loc.landmark} onChange={(e) => set('landmark', e.target.value)} className="rounded-sm" />
            <div className="grid grid-cols-2 gap-2">
                <Input placeholder="City / town *" value={loc.city} onChange={(e) => set('city', e.target.value)} className="rounded-sm" />
                <Select value={loc.state || undefined} onValueChange={(v) => set('state', v)}>
                    <SelectTrigger className="rounded-sm"><SelectValue placeholder="State *" /></SelectTrigger>
                    <SelectContent>{NIGERIAN_STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
                </Select>
            </div>
        </div>
    );
}

/** Sender: find a driver already returning on a corridor (e.g. Lagos → Kano) and book space. */
export default function ReturnTripsPage() {
    const { user } = useAuth();
    const navigate = useNavigate();
    const [data, setData] = useState(null);
    const [filters, setFilters] = useState({ origin_state: '', destination_state: '', cargo_type: '' });
    const [trip, setTrip] = useState(null);
    const [form, setForm] = useState(null);
    const [submitting, setSubmitting] = useState(false);

    const load = useCallback(async () => {
        try {
            const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
            setData((await axios.get(`${API}/return-trips`, { params })).data);
        } catch (err) {
            toast.error(apiError(err, 'Could not load return trips'));
            setData({ trips: [], cargo_options: [] });
        }
    }, [filters]);
    useEffect(() => { load(); }, [load]);

    const cargoLabel = (v) => (data?.cargo_options || []).find((c) => c.value === v)?.label || v;
    const open = (t) => {
        setTrip(t);
        setForm({
            items: [newItem()], vehicle_size: '',
            pickup_location: blankLoc(t.origin_city || '', t.origin_state),
            delivery_location: blankLoc(t.destination_city || '', t.destination_state),
            recipient_is_sender: false, recipient_name: '', recipient_phone: '', recipient_email: '',
            offered_price: t.price ? String(Math.round(t.price)) : '', payment_method: 'transfer', notes: '',
        });
    };
    const setItem = (i, k, v) => setForm((f) => ({ ...f, items: f.items.map((it, j) => (j === i ? { ...it, [k]: v } : it)) }));

    const book = async (e) => {
        e.preventDefault();
        if (form.items.some((it) => !it.name.trim())) return toast.error('Name every item');
        for (const [lbl, loc] of [['pickup', form.pickup_location], ['drop-off', form.delivery_location]]) {
            if (!loc.address.trim() || !loc.city.trim() || !loc.state) return toast.error(`Add the ${lbl} street, city and state`);
        }
        if (!form.recipient_is_sender && !form.recipient_phone.trim() && !form.recipient_email.trim()) {
            return toast.error("Add the recipient's phone, or choose \"I'm receiving it\"");
        }
        if (!trip.price && !(Number(form.offered_price) >= 500)) return toast.error('Enter your offer (min ₦500)');
        setSubmitting(true);
        try {
            const res = await axios.post(`${API}/return-trips/${trip.id}/book`, {
                order_type: 'delivery',
                items: form.items.map((it) => ({ ...it, unit: (it.unit || '').trim() || 'piece' })),
                pickup_location: fmtLoc(form.pickup_location),
                delivery_location: fmtLoc(form.delivery_location),
                vehicle_size: form.vehicle_size || null,
                recipient_is_sender: !!form.recipient_is_sender,
                recipient_name: form.recipient_is_sender ? null : (form.recipient_name.trim() || null),
                recipient_phone: form.recipient_is_sender ? null : (form.recipient_phone.trim() || null),
                recipient_email: form.recipient_is_sender ? null : (form.recipient_email.trim() || null),
                offered_price: form.offered_price ? Number(form.offered_price) : null,
                payment_method: form.payment_method,
                notes: form.notes.trim() || null,
            });
            toast.success('Request sent — the driver can accept or send their price');
            setTrip(null);
            navigate(`/orders/${res.data.id}`);
        } catch (err) {
            toast.error(apiError(err, 'Could not book this return trip'));
        } finally {
            setSubmitting(false);
        }
    };

    const stateFilter = (key, placeholder) => (
        <Select value={filters[key] || 'any'} onValueChange={(v) => setFilters((f) => ({ ...f, [key]: v === 'any' ? '' : v }))}>
            <SelectTrigger className="rounded-sm"><SelectValue placeholder={placeholder} /></SelectTrigger>
            <SelectContent><SelectItem value="any">{placeholder}</SelectItem>{NIGERIAN_STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
        </Select>
    );

    return (
        <DashboardLayout>
            <div className="max-w-5xl mx-auto space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl sm:text-3xl flex items-center gap-2"><Route className="w-7 h-7 text-primary" />Return trips</h1>
                    <p className="text-muted-foreground text-sm mt-1">Verified drivers heading back on a route — from bikes and tricycles to vans and trucks. Book space for your goods — often cheaper than a dedicated trip.</p>
                </div>

                <Card className="rounded-sm"><CardContent className="p-4 grid sm:grid-cols-3 gap-3">
                    {stateFilter('origin_state', 'Any origin state')}
                    {stateFilter('destination_state', 'Any destination state')}
                    <Select value={filters.cargo_type || 'any'} onValueChange={(v) => setFilters((f) => ({ ...f, cargo_type: v === 'any' ? '' : v }))}>
                        <SelectTrigger className="rounded-sm"><SelectValue placeholder="Any goods" /></SelectTrigger>
                        <SelectContent><SelectItem value="any">Any goods</SelectItem>{(data?.cargo_options || []).map((c) => <SelectItem key={c.value} value={c.value}>{c.label}</SelectItem>)}</SelectContent>
                    </Select>
                </CardContent></Card>

                {!data ? (
                    <div className="flex justify-center py-16"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                ) : data.trips.length === 0 ? (
                    <Card className="rounded-sm"><CardContent className="py-12 text-center space-y-2">
                        <Truck className="w-12 h-12 mx-auto text-muted-foreground/50" />
                        <h3 className="font-heading font-bold text-lg">No return trips on this route yet</h3>
                        <p className="text-sm text-muted-foreground">Try other states, or post your delivery for later so drivers can send offers.</p>
                        <Button variant="outline" className="rounded-sm" onClick={() => navigate('/orders/new')}>Post a delivery</Button>
                    </CardContent></Card>
                ) : (
                    <div className="grid md:grid-cols-2 gap-4">
                        {data.trips.map((t) => (
                            <Card key={t.id} className="rounded-sm hover:border-primary/40 transition-all" data-testid="return-trip-card">
                                <CardContent className="p-5 space-y-3">
                                    <div className="flex items-start justify-between gap-3">
                                        <div>
                                            <div className="flex items-center gap-2 font-heading font-bold text-lg">{t.origin_city || t.origin_state}<ArrowRight className="w-4 h-4 text-primary" />{t.destination_city || t.destination_state}</div>
                                            <p className="text-xs text-muted-foreground">{t.origin_state} → {t.destination_state}</p>
                                        </div>
                                        {t.price ? <div className="text-right"><div className="font-heading font-bold text-lg text-primary">{naira(t.price)}</div><div className="text-[11px] text-muted-foreground">asking</div></div>
                                            : <Badge variant="outline">Make an offer</Badge>}
                                    </div>
                                    <div className="flex flex-wrap gap-1.5">{(t.cargo_types || []).map((c) => <Badge key={c} variant="secondary" className="text-[11px]">{cargoLabel(c)}</Badge>)}</div>
                                    <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
                                        {t.vehicle ? <VehicleDetails vehicle={t.vehicle} /> : <span className="inline-flex items-center gap-1 text-foreground font-medium"><Truck className="w-3.5 h-3.5 text-primary" />{t.vehicle_label}</span>}
                                        {t.vehicle_wheels ? <span>{t.vehicle_wheels} wheels</span> : null}
                                        <span className="inline-flex items-center gap-1"><Calendar className="w-3.5 h-3.5" />{t.depart_date}{t.depart_time ? ` · ${t.depart_time}` : ''}</span>
                                    </div>
                                    {t.capacity_note && <p className="text-xs text-muted-foreground">{t.capacity_note}</p>}
                                    {t.upfront_percent > 0 && (
                                        <p className="text-xs flex items-center gap-1.5"><UpfrontBadge percent={t.upfront_percent} price={t.price} />
                                            <span className="text-muted-foreground">paid to the driver before pickup</span></p>
                                    )}
                                    <div className="flex items-center justify-between pt-2 border-t text-xs">
                                        <span className="flex items-center gap-1.5"><ShieldCheck className="w-3.5 h-3.5 text-emerald-600" /><span className="font-medium">{t.driver?.name}</span>
                                            <Star className="w-3 h-3 fill-yellow-400 text-yellow-400" />{t.driver?.rating ? Number(t.driver.rating).toFixed(1) : 'New'} · {t.driver?.total_trips || 0} trips</span>
                                        <Button size="sm" className="rounded-sm" onClick={() => open(t)} data-testid="book-return-trip">Send my goods</Button>
                                    </div>
                                </CardContent>
                            </Card>
                        ))}
                    </div>
                )}

                <Dialog open={!!trip} onOpenChange={(v) => !v && setTrip(null)}>
                    <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
                        <DialogHeader>
                            <DialogTitle className="font-heading">{trip?.origin_city || trip?.origin_state} → {trip?.destination_city || trip?.destination_state} · {trip?.depart_date}</DialogTitle>
                            <DialogDescription>Tell the driver what you're sending. They'll accept or send their price; you can each counter twice.</DialogDescription>
                        </DialogHeader>
                        {form && (
                            <form onSubmit={book} className="space-y-4">
                                <div className="space-y-2">
                                    <div className="flex items-center justify-between">
                                        <Label>Items, photos &amp; quantity *</Label>
                                        <Button type="button" size="sm" variant="outline" onClick={() => setForm((f) => ({ ...f, items: [...f.items, newItem()] }))}><Plus className="w-3.5 h-3.5 mr-1" />Add item</Button>
                                    </div>
                                    {form.items.map((it, i) => (
                                        <div key={i} className="grid grid-cols-12 gap-2 items-center">
                                            <Input className="col-span-5 rounded-sm" placeholder="Item (e.g. paint drums)" value={it.name} onChange={(e) => setItem(i, 'name', e.target.value)} />
                                            <Input className="col-span-2 rounded-sm" type="number" min="1" placeholder="Qty" value={it.quantity} onChange={(e) => setItem(i, 'quantity', parseInt(e.target.value, 10) || 1)} />
                                            <Input className="col-span-2 rounded-sm" placeholder="Unit (bags, cartons…)" value={it.unit} onChange={(e) => setItem(i, 'unit', e.target.value)} />
                                            <div className="col-span-3 flex items-center gap-1">
                                                <ItemPhotoInput value={it.image_url} onChange={(url) => setItem(i, 'image_url', url || null)} testId={`rt-item-photo-${i}`} />
                                                {form.items.length > 1 && <Button type="button" size="icon" variant="ghost" onClick={() => setForm((f) => ({ ...f, items: f.items.filter((_, j) => j !== i) }))}><Trash2 className="w-4 h-4" /></Button>}
                                            </div>
                                        </div>
                                    ))}
                                </div>
                                <div className="grid sm:grid-cols-2 gap-3">
                                    <div className="space-y-1"><Label>Load size</Label>
                                        <Select value={form.vehicle_size || 'any'} onValueChange={(v) => setForm({ ...form, vehicle_size: v === 'any' ? '' : v })}>
                                            <SelectTrigger className="rounded-sm"><SelectValue /></SelectTrigger>
                                            <SelectContent>{SIZES.map((s) => <SelectItem key={s.value || 'any'} value={s.value || 'any'}>{s.label}</SelectItem>)}</SelectContent>
                                        </Select>
                                    </div>
                                    <div className="space-y-1"><Label>Your offer (₦){trip?.price ? ` — asking ${naira(trip.price)}` : ' *'}</Label>
                                        <Input type="number" min="500" value={form.offered_price} onChange={(e) => setForm({ ...form, offered_price: e.target.value })} className="rounded-sm" />
                                    </div>
                                </div>
                                <div className="grid sm:grid-cols-2 gap-4 pt-2 border-t">
                                    <AddressFields label="Pickup" loc={form.pickup_location} onChange={(loc) => setForm({ ...form, pickup_location: loc })} />
                                    <AddressFields label="Drop-off" loc={form.delivery_location} onChange={(loc) => setForm({ ...form, delivery_location: loc })} />
                                </div>
                                <RecipientSection formData={form} setFormData={setForm} user={user} />
                                {!form.recipient_is_sender && (
                                    <div className="grid sm:grid-cols-3 gap-2">
                                        <Input placeholder="Recipient name" value={form.recipient_name} onChange={(e) => setForm({ ...form, recipient_name: e.target.value })} className="rounded-sm" />
                                        <Input type="tel" placeholder="Recipient phone *" value={form.recipient_phone} onChange={(e) => setForm({ ...form, recipient_phone: e.target.value })} className="rounded-sm" />
                                        <Input type="email" placeholder="Recipient email" value={form.recipient_email} onChange={(e) => setForm({ ...form, recipient_email: e.target.value })} className="rounded-sm" />
                                    </div>
                                )}
                                <div className="grid grid-cols-2 gap-2">
                                    {[['transfer', 'Bank transfer'], ['cash', 'Cash']].map(([v, l]) => (
                                        <button key={v} type="button" onClick={() => setForm({ ...form, payment_method: v })}
                                            className={`p-2.5 rounded-sm border-2 text-sm ${form.payment_method === v ? 'border-primary bg-primary/5' : 'border-border'}`}>{l}</button>
                                    ))}
                                </div>
                                <Textarea placeholder="Notes for the driver (optional)" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className="rounded-sm" />
                                <div className="flex gap-2">
                                    <Button type="button" variant="ghost" className="flex-1 rounded-sm" onClick={() => setTrip(null)}>Cancel</Button>
                                    <Button type="submit" disabled={submitting} className="flex-1 h-11 rounded-sm">{submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Send request to driver'}</Button>
                                </div>
                            </form>
                        )}
                    </DialogContent>
                </Dialog>
            </div>
        </DashboardLayout>
    );
}
