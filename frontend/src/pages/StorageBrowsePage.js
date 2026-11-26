// /storage — businesses find storage space and request it; /storage/my-requests — their requests.
import { useCallback, useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
    Search, Warehouse, Loader2, MapPin, Ruler, Send, Phone, MessageCircle, Mail, CheckCircle2, ShieldCheck,
} from 'lucide-react';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { apiError } from '@/lib/apiError';
import { NIGERIAN_STATES } from '@/lib/nigeria';
import {
    API, TYPE_LABELS, MODE_LABELS, CATEGORY_LABELS, PERISHABLE_LABELS, priceLine, fmtDate, waLink, PhotoGallery, naira,
} from '@/components/storage/storageShared';

const ANY = '__any';
const STATUS_TONE = {
    pending: 'bg-amber-100 text-amber-800 border-amber-200',
    accepted: 'bg-blue-100 text-blue-800 border-blue-200',
    active: 'bg-green-100 text-green-800 border-green-200',
    expired: 'bg-orange-100 text-orange-800 border-orange-200',
    declined: 'bg-muted text-muted-foreground',
    cancelled: 'bg-muted text-muted-foreground',
};

export default function StorageBrowsePage() {
    const location = useLocation();
    const navigate = useNavigate();
    const tab = location.pathname.endsWith('/my-requests') ? 'mine' : 'browse';

    return (
        <DashboardLayout>
            <div className="space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="storage-browse-title">Find storage</h1>
                    <p className="text-muted-foreground mt-1">Warehouses, cold rooms and mini storage near you — whole spaces or shared by m².</p>
                </div>
                <Tabs value={tab} onValueChange={(v) => navigate(v === 'mine' ? '/storage/my-requests' : '/storage')}>
                    <TabsList>
                        <TabsTrigger value="browse">Find space</TabsTrigger>
                        <TabsTrigger value="mine">My requests</TabsTrigger>
                    </TabsList>
                </Tabs>
                {tab === 'browse' ? <Browse onRequested={() => navigate('/storage/my-requests')} /> : <MyRequests />}
            </div>
        </DashboardLayout>
    );
}

function Browse({ onRequested }) {
    const [filters, setFilters] = useState({ state: ANY, asset_type: ANY, rental_mode: ANY, storage_type: ANY, vehicle: ANY, q: '', min_sqm: '' });
    const [listings, setListings] = useState([]);
    const [loading, setLoading] = useState(true);
    const [open, setOpen] = useState(null);

    const search = useCallback(async (f) => {
        setLoading(true);
        try {
            const params = {};
            if (f.state !== ANY) params.state = f.state;
            if (f.asset_type !== ANY) params.asset_type = f.asset_type;
            if (f.rental_mode !== ANY) params.rental_mode = f.rental_mode;
            if (f.q.trim()) params.q = f.q.trim();
            if (f.min_sqm) params.min_sqm = f.min_sqm;
            if (f.storage_type !== ANY) params.storage_type = f.storage_type;
            if (f.vehicle !== ANY) params.vehicle = f.vehicle;
            const res = await axios.get(`${API}/storage/browse`, { params });
            setListings(res.data.listings || []);
        } catch (error) {
            toast.error(apiError(error, 'Failed to load storage spaces'));
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { search(filters); }, []); // eslint-disable-line react-hooks/exhaustive-deps

    const set = (k) => (v) => setFilters((p) => ({ ...p, [k]: v?.target ? v.target.value : v }));

    return (
        <>
            <Card className="rounded-sm">
                <CardContent className="p-4">
                    <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6" onSubmit={(e) => { e.preventDefault(); search(filters); }}>
                        <Input placeholder="Search name or area" value={filters.q} onChange={set('q')} className="rounded-sm lg:col-span-2" />
                        <Select value={filters.state} onValueChange={set('state')}>
                            <SelectTrigger className="rounded-sm"><SelectValue placeholder="State" /></SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ANY}>All states</SelectItem>
                                {NIGERIAN_STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
                            </SelectContent>
                        </Select>
                        <Select value={filters.asset_type} onValueChange={set('asset_type')}>
                            <SelectTrigger className="rounded-sm"><SelectValue placeholder="Type" /></SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ANY}>All types</SelectItem>
                                {Object.entries(TYPE_LABELS).map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                            </SelectContent>
                        </Select>
                        <Select value={filters.rental_mode} onValueChange={set('rental_mode')}>
                            <SelectTrigger className="rounded-sm"><SelectValue placeholder="Whole or shared" /></SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ANY}>Whole or shared</SelectItem>
                                <SelectItem value="full">Whole space</SelectItem>
                                <SelectItem value="shared_slot">Shared (by m²)</SelectItem>
                            </SelectContent>
                        </Select>
                        <Select value={filters.storage_type} onValueChange={set('storage_type')}>
                            <SelectTrigger className="rounded-sm"><SelectValue placeholder="Storage type" /></SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ANY}>Any storage type</SelectItem>
                                <SelectItem value="dry">Dry storage</SelectItem>
                                <SelectItem value="cold">Cold storage</SelectItem>
                                <SelectItem value="climate_controlled">Climate-controlled</SelectItem>
                                <SelectItem value="hazmat">HAZMAT zone</SelectItem>
                            </SelectContent>
                        </Select>
                        <Select value={filters.vehicle} onValueChange={set('vehicle')}>
                            <SelectTrigger className="rounded-sm"><SelectValue placeholder="My vehicle" /></SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ANY}>Any vehicle access</SelectItem>
                                {['motorcycle', 'tricycle', 'car', 'van', 'truck', 'reefer_truck', 'tanker'].map((v) => (
                                    <SelectItem key={v} value={v}>{v.replace('_', ' ')} can reach</SelectItem>
                                ))}
                            </SelectContent>
                        </Select>
                        <Button type="submit" className="rounded-sm"><Search className="w-4 h-4 mr-2" /> Search</Button>
                    </form>
                </CardContent>
            </Card>

            {loading ? (
                <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>
            ) : listings.length === 0 ? (
                <Card className="rounded-sm">
                    <CardContent className="py-12 text-center">
                        <Warehouse className="w-10 h-10 mx-auto text-muted-foreground mb-3" />
                        <p className="font-medium">No spaces match yet</p>
                        <p className="text-sm text-muted-foreground mt-1">New storage owners join every week — try another state or type.</p>
                    </CardContent>
                </Card>
            ) : (
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {listings.map((l) => (
                        <Card key={l.id} className="rounded-sm overflow-hidden cursor-pointer hover:shadow-md transition-shadow"
                            onClick={() => setOpen(l)} data-testid={`storage-card-${l.id}`}>
                            <div className="aspect-[4/3] bg-muted relative">
                                {l.photos?.[0] && <img src={l.photos[0]} alt="" className="w-full h-full object-cover" />}
                                <Badge className="absolute top-2 left-2 rounded-sm bg-black/70">{TYPE_LABELS[l.asset_type]}</Badge>
                                {l.rental_mode === 'shared_slot' && <Badge className="absolute top-2 right-2 rounded-sm bg-blue-600">Shared</Badge>}
                            </div>
                            <CardContent className="p-4 space-y-1">
                                <p className="font-medium truncate">{l.name}</p>
                                <p className="text-sm text-muted-foreground flex items-center gap-1"><MapPin className="w-3.5 h-3.5" />{[l.city, l.state].filter(Boolean).join(', ')}</p>
                                <p className="text-sm text-muted-foreground flex items-center gap-1"><Ruler className="w-3.5 h-3.5" />{l.floor_area_sqm} m²</p>
                                {l.storage_type_labels?.length > 0 && <p className="text-xs text-muted-foreground">{l.storage_type_labels.join(' · ')}</p>}
                                <p className="text-sm font-semibold pt-1">{priceLine(l)}</p>
                            </CardContent>
                        </Card>
                    ))}
                </div>
            )}

            <ListingDialog listing={open} onClose={() => setOpen(null)} onRequested={() => { setOpen(null); onRequested(); }} />
        </>
    );
}

function ListingDialog({ listing, onClose, onRequested }) {
    const [form, setForm] = useState({ goods_description: '', billing_period: 'monthly', space_sqm: '', start_date: '', duration_months: '', notes: '', contact_phone: '' });
    const [sending, setSending] = useState(false);

    useEffect(() => {
        if (listing) setForm({ goods_description: '', billing_period: 'monthly', space_sqm: '', start_date: '', duration_months: '', notes: '', contact_phone: '' });
    }, [listing]);

    if (!listing) return null;
    const l = listing;
    const set = (k) => (e) => setForm((p) => ({ ...p, [k]: e.target.value }));

    const send = async (e) => {
        e.preventDefault();
        if (form.goods_description.trim().length < 3) return toast.error('Tell the owner what you want to store');
        setSending(true);
        try {
            await axios.post(`${API}/storage/listings/${l.id}/requests`, {
                goods_description: form.goods_description.trim(),
                billing_period: form.billing_period,
                space_sqm: form.space_sqm ? Number(form.space_sqm) : null,
                start_date: form.start_date || null,
                duration_months: form.duration_months ? Number(form.duration_months) : null,
                notes: form.notes.trim() || null,
                contact_phone: form.contact_phone.trim() || null,
            });
            toast.success('Request sent — the owner will get back to you');
            onRequested();
        } catch (error) {
            toast.error(apiError(error, 'Could not send request'));
        } finally {
            setSending(false);
        }
    };

    return (
        <Dialog open={!!listing} onOpenChange={(o) => !o && onClose()}>
            <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle className="font-heading">{l.name}</DialogTitle>
                    <DialogDescription className="flex items-center gap-1">
                        <MapPin className="w-3.5 h-3.5" /> {[l.city, l.state].filter(Boolean).join(', ')} · {TYPE_LABELS[l.asset_type]} · {MODE_LABELS[l.rental_mode]}
                    </DialogDescription>
                </DialogHeader>
                <PhotoGallery photos={l.photos} />
                <div className="grid gap-4 sm:grid-cols-2 text-sm">
                    <div className="space-y-1">
                        <p className="text-lg font-semibold">{priceLine(l)}</p>
                        <p><span className="text-muted-foreground">Floor area:</span> {l.floor_area_sqm} m²{l.height_m ? ` · ${l.height_m} m high` : ''}</p>
                        {l.capacity_mt && <p><span className="text-muted-foreground">Max load:</span> {l.capacity_mt} t</p>}
                        <p><span className="text-muted-foreground">Goods:</span> {CATEGORY_LABELS[l.storage_category]}, {PERISHABLE_LABELS[l.perishable_type]?.toLowerCase()}</p>
                        {l.storage_type_labels?.length > 0 && <p><span className="text-muted-foreground">Storage:</span> {l.storage_type_labels.join(', ')}</p>}
                        {l.temp_min_c !== null && l.temp_min_c !== undefined && <p><span className="text-muted-foreground">Temperature:</span> {l.temp_min_c}°C to {l.temp_max_c}°C</p>}
                        {l.vehicle_access?.length > 0 && <p><span className="text-muted-foreground">Vehicle access:</span> {l.vehicle_access.map((v) => v.replace('_', ' ')).join(', ')}</p>}
                        {l.min_booking_days > 1 && <p><span className="text-muted-foreground">Minimum:</span> {l.min_booking_days} days</p>}
                        {l.provider && (
                            <p className="flex items-center gap-1 pt-1">
                                <span className="text-muted-foreground">Owner:</span> {l.provider.business_name}
                                {l.provider.verified && <ShieldCheck className="w-4 h-4 text-green-600" title="Verified" />}
                            </p>
                        )}
                    </div>
                    <div className="space-y-2">
                        {(l.facility_labels?.length > 0 || l.features?.length > 0) && (
                            <div className="flex flex-wrap gap-1.5">
                                {[...(l.facility_labels || []), ...(l.features || [])].map((f) => <Badge key={f} variant="outline" className="rounded-sm font-normal">{f}</Badge>)}
                            </div>
                        )}
                        {l.allowed_items?.length > 0 && <p className="text-muted-foreground">Good for: {l.allowed_items.join(', ')}</p>}
                    </div>
                </div>
                {l.description && <p className="text-sm whitespace-pre-line">{l.description}</p>}

                <form onSubmit={send} className="space-y-3 border-t pt-4">
                    <p className="font-medium">Request this space</p>
                    <p className="text-xs text-muted-foreground">
                        Pay rent monthly or yearly through strapQ (plus a small service fee) once the owner accepts.
                        The exact address and the owner's phone are shared as soon as you pay.
                    </p>
                    <div className="space-y-1.5">
                        <Label>How do you want to pay rent?</Label>
                        <div className="grid grid-cols-2 gap-2" data-testid="storage-billing-period">
                            {[{ v: 'monthly', t: 'Monthly' }, { v: 'yearly', t: 'Yearly' }].map(({ v, t }) => (
                                <button key={v} type="button" onClick={() => setForm((p) => ({ ...p, billing_period: v }))}
                                    className={`rounded-sm border-2 p-2 text-sm font-medium ${form.billing_period === v ? 'border-primary bg-primary/5' : 'border-border'}`}>
                                    {t}
                                </button>
                            ))}
                        </div>
                    </div>
                    <div className="space-y-1.5">
                        <Label>What do you want to store? *</Label>
                        <Input value={form.goods_description} onChange={set('goods_description')} placeholder="e.g. 300 cartons of beverages" className="rounded-sm" maxLength={500} data-testid="storage-request-goods" />
                    </div>
                    <div className="grid gap-3 grid-cols-2 sm:grid-cols-3">
                        <div className="space-y-1.5">
                            <Label>Space needed (m²)</Label>
                            <Input type="number" min="0" max={l.floor_area_sqm || undefined} value={form.space_sqm} onChange={set('space_sqm')} className="rounded-sm" />
                        </div>
                        <div className="space-y-1.5">
                            <Label>From</Label>
                            <Input type="date" value={form.start_date} onChange={set('start_date')} className="rounded-sm" />
                        </div>
                        <div className="space-y-1.5">
                            <Label>Planned duration (months)</Label>
                            <Input type="number" min="1" max="60" value={form.duration_months} onChange={set('duration_months')} className="rounded-sm" />
                        </div>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                        <div className="space-y-1.5">
                            <Label>Phone for the owner</Label>
                            <Input value={form.contact_phone} onChange={set('contact_phone')} placeholder="Defaults to your account phone" className="rounded-sm" />
                        </div>
                        <div className="space-y-1.5">
                            <Label>Notes</Label>
                            <Textarea rows={1} value={form.notes} onChange={set('notes')} className="rounded-sm" maxLength={2000} />
                        </div>
                    </div>
                    <Button type="submit" className="w-full rounded-sm" disabled={sending} data-testid="send-storage-request">
                        {sending ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Send className="w-4 h-4 mr-2" />} Send request
                    </Button>
                </form>
            </DialogContent>
        </Dialog>
    );
}

function MyRequests() {
    const [requests, setRequests] = useState([]);
    const [loading, setLoading] = useState(true);

    const load = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/storage/requests/sent`);
            setRequests(res.data.requests || []);
        } catch (error) {
            toast.error(apiError(error, 'Failed to load your requests'));
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);

    const cancel = async (r) => {
        if (!window.confirm('Cancel this request?')) return;
        try {
            await axios.post(`${API}/storage/requests/${r.id}/cancel`);
            toast.success('Request cancelled');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Could not cancel'));
        }
    };

    if (loading) return <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>;
    if (requests.length === 0) {
        return (
            <Card className="rounded-sm">
                <CardContent className="py-12 text-center">
                    <Warehouse className="w-10 h-10 mx-auto text-muted-foreground mb-3" />
                    <p className="font-medium">No requests yet</p>
                    <p className="text-sm text-muted-foreground mt-1">Find a space and send a request — owners usually reply within a day.</p>
                </CardContent>
            </Card>
        );
    }
    return (
        <div className="space-y-3">
            {requests.map((r) => {
                const o = r.owner || {};
                return (
                    <Card key={r.id} className="rounded-sm">
                        <CardContent className="p-4 space-y-3">
                            <div className="flex items-start justify-between gap-3">
                                <div className="flex gap-3 min-w-0">
                                    {r.listing?.photo && <img src={r.listing.photo} alt="" className="w-14 h-14 rounded-sm object-cover shrink-0" />}
                                    <div className="min-w-0">
                                        <p className="font-medium truncate">{r.listing?.name}</p>
                                        <p className="text-sm text-muted-foreground truncate">{o.business_name} · {[r.listing?.city, r.listing?.state].filter(Boolean).join(', ')} · sent {fmtDate(r.created_at)}</p>
                                    </div>
                                </div>
                                <Badge variant="outline" className={`rounded-sm capitalize ${STATUS_TONE[r.status] || ''}`}>{r.status}</Badge>
                            </div>
                            <p className="text-sm"><span className="text-muted-foreground">Goods:</span> {r.goods_description}{r.space_sqm ? ` · ${r.space_sqm} m²` : ''}</p>
                            {r.decline_reason && <p className="text-sm text-muted-foreground">Owner's note: {r.decline_reason}</p>}
                            {['accepted', 'active', 'expired'].includes(r.status) && r.payment && (
                                <RentPayment r={r} onPaid={load} />
                            )}
                            {['active', 'expired'].includes(r.status) && (
                                <div className="rounded-sm border bg-green-50/50 dark:bg-green-950/20 p-3 text-sm space-y-2">
                                    <p className="flex items-center gap-1 font-medium"><CheckCircle2 className="w-4 h-4 text-green-600" /> Booked — contact the owner to arrange move-in</p>
                                    {r.listing?.address && <p><span className="text-muted-foreground">Address:</span> {r.listing.address}</p>}
                                    <div className="flex flex-wrap gap-2">
                                        {o.phone && <Button size="sm" variant="outline" className="rounded-sm h-8" asChild><a href={`tel:${o.phone}`}><Phone className="w-4 h-4 mr-1" />{o.phone}</a></Button>}
                                        {o.whatsapp && (
                                            <Button size="sm" variant="outline" className="rounded-sm h-8" asChild>
                                                <a href={waLink(o.whatsapp, `Hello, I found your space "${r.listing?.name}" on strapQ.`)} target="_blank" rel="noreferrer">
                                                    <MessageCircle className="w-4 h-4 mr-1" /> WhatsApp
                                                </a>
                                            </Button>
                                        )}
                                        {o.email && <Button size="sm" variant="outline" className="rounded-sm h-8" asChild><a href={`mailto:${o.email}`}><Mail className="w-4 h-4 mr-1" />Email</a></Button>}
                                    </div>
                                </div>
                            )}
                            {r.status === 'pending' && (
                                <div className="flex justify-end">
                                    <Button size="sm" variant="outline" className="rounded-sm" onClick={() => cancel(r)}>Cancel request</Button>
                                </div>
                            )}
                        </CardContent>
                    </Card>
                );
            })}
        </div>
    );
}

function RentPayment({ r, onPaid }) {
    const p = r.payment;
    const [periods, setPeriods] = useState(1);
    const [paying, setPaying] = useState(false);
    const unit = p.billing_period === 'yearly' ? 'year' : 'month';
    const rent = p.rent_per_period * periods;
    const fee = Math.round(rent * p.platform_fee_rate * 100) / 100;
    const total = rent + fee;
    const first = r.status === 'accepted';

    const pay = async () => {
        setPaying(true);
        try {
            const res = await axios.post(`${API}/storage/requests/${r.id}/pay`, { periods });
            toast.success(first ? 'Paid — your space is booked. The owner\'s contact is now visible.'
                : `Renewed until ${fmtDate(res.data.payment.paid_until)}`);
            onPaid();
        } catch (error) {
            const d = error?.response?.data?.detail;
            if (error?.response?.status === 402 && d?.code === 'insufficient_wallet') {
                toast.error(d.message, { action: { label: 'Top up', onClick: () => { window.location.href = '/wallet'; } } });
            } else {
                toast.error(apiError(error, 'Payment failed'));
            }
        } finally {
            setPaying(false);
        }
    };

    return (
        <div className="rounded-sm border border-primary/30 bg-primary/5 p-3 text-sm space-y-2" data-testid="rent-payment">
            <p className="font-medium">
                {first ? 'Accepted — pay to confirm your booking'
                    : r.status === 'expired' ? 'Your paid period has ended — renew to keep the space'
                    : `Paid until ${fmtDate(p.paid_until)}`}
            </p>
            <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                    <Label className="text-xs">Pay for</Label>
                    <select value={periods} onChange={(e) => setPeriods(Number(e.target.value))}
                        className="h-9 rounded-sm border bg-background px-2 text-sm">
                        {Array.from({ length: p.billing_period === 'yearly' ? 5 : 12 }, (_, i) => i + 1).map((n) => (
                            <option key={n} value={n}>{n} {unit}{n > 1 ? 's' : ''}</option>
                        ))}
                    </select>
                </div>
                <div className="text-xs text-muted-foreground leading-5">
                    Rent {naira(rent)} + strapQ fee ({(p.platform_fee_rate * 100).toFixed(0)}%) {naira(fee)}
                    <div className="text-sm font-semibold text-foreground">Total {naira(total)}</div>
                </div>
                <Button size="sm" className="rounded-sm ml-auto" onClick={pay} disabled={paying} data-testid="pay-rent-btn">
                    {paying ? <Loader2 className="w-4 h-4 animate-spin" /> : first ? `Pay ${naira(total)}` : 'Renew'}
                </Button>
            </div>
            <p className="text-xs text-muted-foreground">Paid from your strapQ wallet. Top up by bank transfer to your strapQ account number on the Wallet page.</p>
        </div>
    );
}
