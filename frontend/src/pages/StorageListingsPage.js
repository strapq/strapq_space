// /storage/listings — storage owners list their spaces (free) and manage billing.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
    Plus, Warehouse, Loader2, Pencil, Eye, EyeOff, Trash2, Inbox, CreditCard, Info, AlertCircle, LocateFixed,
} from 'lucide-react';
import { VehicleTypePicker } from '@/components/VehicleTypePicker';
import { CameraPhotoGrid } from '@/components/storage/CameraPhotoGrid';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { apiError } from '@/lib/apiError';
import { NIGERIAN_STATES } from '@/lib/nigeria';
import {
    API, TYPE_LABELS, MODE_LABELS, CATEGORY_LABELS, PERISHABLE_LABELS, SUB_STATUS,
    naira, priceLine, fmtDate,
} from '@/components/storage/storageShared';

const EMPTY = {
    name: '', asset_type: 'warehouse', rental_mode: 'full', description: '',
    address: '', city: '', state: '', floor_area_sqm: '', length_m: '', width_m: '', height_m: '',
    capacity_mt: '', price_per_month: '', price_per_slot: '', min_booking_days: '30',
    storage_category: 'non_agricultural', perishable_type: 'non_perishable',
    allowed_items: '', features: [], temp_min_c: '', temp_max_c: '',
    photos_outside: [], photos_inside: [], storage_types: [], facilities: [], vehicle_access: [],
    lat: null, lng: null,
};
const TEMP_ZONES = ['cold', 'climate_controlled'];
const needsTemp = (f) => f.asset_type === 'cold_storage' || (f.storage_types || []).some((z) => TEMP_ZONES.includes(z));

const num = (v) => (v === '' || v === null || v === undefined ? null : Number(v));

function toForm(l) {
    if (!l) return { ...EMPTY };
    const s = (v) => (v === null || v === undefined ? '' : String(v));
    return {
        name: l.name || '', asset_type: l.asset_type || 'warehouse', rental_mode: l.rental_mode || 'full',
        description: l.description || '', address: l.address || '', city: l.city || '', state: l.state || '',
        floor_area_sqm: s(l.floor_area_sqm), length_m: s(l.length_m), width_m: s(l.width_m), height_m: s(l.height_m),
        capacity_mt: s(l.capacity_mt), price_per_month: s(l.price_per_month), price_per_slot: s(l.price_per_slot),
        min_booking_days: s(l.min_booking_days || 30),
        storage_category: l.storage_category || 'non_agricultural', perishable_type: l.perishable_type || 'non_perishable',
        allowed_items: (l.allowed_items || []).join(', '), features: l.features || [],
        temp_min_c: s(l.temp_min_c), temp_max_c: s(l.temp_max_c),
        photos_outside: l.photos_outside || [], photos_inside: l.photos_inside || [],
        storage_types: l.storage_types || [], facilities: l.facilities || [], vehicle_access: l.vehicle_access || [],
        lat: l.lat ?? null, lng: l.lng ?? null,
    };
}

function toPayload(f) {
    return {
        name: f.name.trim(), asset_type: f.asset_type, rental_mode: f.rental_mode, description: f.description.trim(),
        address: f.address.trim(), city: f.city.trim(), state: f.state,
        floor_area_sqm: num(f.floor_area_sqm), length_m: num(f.length_m), width_m: num(f.width_m), height_m: num(f.height_m),
        capacity_mt: num(f.capacity_mt),
        price_per_month: f.rental_mode === 'full' ? num(f.price_per_month) : null,
        price_per_slot: f.rental_mode === 'shared_slot' ? num(f.price_per_slot) : null,
        min_booking_days: num(f.min_booking_days) || 1,
        storage_category: f.storage_category, perishable_type: f.perishable_type,
        allowed_items: f.allowed_items.split(',').map((x) => x.trim()).filter(Boolean),
        features: f.features,
        temp_min_c: needsTemp(f) ? num(f.temp_min_c) : null,
        temp_max_c: needsTemp(f) ? num(f.temp_max_c) : null,
        photos_outside: f.photos_outside, photos_inside: f.photos_inside,
        storage_types: f.storage_types, facilities: f.facilities, vehicle_access: f.vehicle_access,
        lat: f.lat, lng: f.lng,
    };
}

export default function StorageListingsPage() {
    const [searchParams, setSearchParams] = useSearchParams();
    const [config, setConfig] = useState(null);
    const [listings, setListings] = useState([]);
    const [loading, setLoading] = useState(true);
    const [editor, setEditor] = useState({ open: false, listing: null });

    const load = useCallback(async () => {
        try {
            const [c, l] = await Promise.all([
                axios.get(`${API}/storage/config`),
                axios.get(`${API}/storage/listings/mine`),
            ]);
            setConfig(c.data);
            setListings(l.data.listings || []);
        } catch (error) {
            toast.error(apiError(error, 'Failed to load your listings'));
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);

    useEffect(() => {
        if (searchParams.get('new')) {
            setEditor({ open: true, listing: null });
            if (searchParams.get('welcome')) toast.success('Welcome! List your first space — it\'s free.');
            setSearchParams({}, { replace: true });
        }
    }, [searchParams, setSearchParams]);

    const setPublished = async (l, publish) => {
        try {
            await axios.put(`${API}/storage/listings/${l.id}`, { publish });
            toast.success(publish ? 'Submitted — strapQ will review your listing before it goes live' : 'Listing paused');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Could not update listing'));
            if (publish) setEditor({ open: true, listing: l });
        }
    };

    const archive = async (l) => {
        if (!window.confirm(`Remove "${l.name}"? Businesses will no longer see it.`)) return;
        try {
            await axios.delete(`${API}/storage/listings/${l.id}`);
            toast.success('Listing removed');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Could not remove listing'));
        }
    };

    const renew = async (l) => {
        const fee = l.subscription?.monthly_fee;
        if (!window.confirm(`Pay ${naira(fee)} from your wallet for one month on "${l.name}"?`)) return;
        try {
            await axios.post(`${API}/storage/listings/${l.id}/subscription/renew`);
            toast.success('Subscription paid — thank you!');
            load();
        } catch (error) {
            const d = error?.response?.data?.detail;
            if (error?.response?.status === 402) {
                toast.error(d?.message || 'Not enough in your wallet', {
                    action: { label: 'Top up', onClick: () => { window.location.href = '/wallet'; } },
                });
            } else {
                toast.error(apiError(error, 'Payment failed'));
            }
        }
    };

    return (
        <DashboardLayout>
            <div className="space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="storage-listings-title">My Storage</h1>
                        <p className="text-muted-foreground mt-1">List your warehouse or storage space for free and get requests from businesses.</p>
                    </div>
                    <div className="flex gap-2">
                        <Button variant="outline" className="rounded-sm" asChild>
                            <Link to="/storage/requests"><Inbox className="w-4 h-4 mr-2" /> Requests</Link>
                        </Button>
                        <Button className="rounded-sm" onClick={() => setEditor({ open: true, listing: null })} data-testid="new-listing-btn">
                            <Plus className="w-4 h-4 mr-2" /> New listing
                        </Button>
                    </div>
                </div>

                {config && (
                    <Card className="rounded-sm border-blue-200 bg-blue-50/50 dark:bg-blue-950/20">
                        <CardContent className="p-4 flex gap-3">
                            <Info className="w-5 h-5 text-blue-600 shrink-0 mt-0.5" />
                            <div className="text-sm space-y-1">
                                <p className="font-medium">How pricing works</p>
                                <ul className="list-disc pl-4 text-muted-foreground space-y-0.5">
                                    {config.rules.map((r) => <li key={r}>{r}</li>)}
                                </ul>
                                {config.owner_subscription && <p className="text-muted-foreground">
                                    Subscription: {config.types.filter((t) => t.tier === 'large').map((t) => t.label).join(', ')} —{' '}
                                    <b>{naira(config.types.find((t) => t.tier === 'large')?.monthly_fee)}/month</b>;{' '}
                                    {config.types.filter((t) => t.tier === 'small').map((t) => t.label).join(', ')} —{' '}
                                    <b>{naira(config.types.find((t) => t.tier === 'small')?.monthly_fee)}/month</b>, paid from your wallet.
                                </p>}
                            </div>
                        </CardContent>
                    </Card>
                )}

                {loading ? (
                    <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>
                ) : listings.length === 0 ? (
                    <Card className="rounded-sm">
                        <CardContent className="py-12 text-center">
                            <Warehouse className="w-12 h-12 mx-auto text-muted-foreground mb-3" />
                            <p className="font-medium">No listings yet</p>
                            <p className="text-sm text-muted-foreground mt-1 mb-4">Stand at your space and take at least {config?.min_photos || 5} photos outside and {config?.min_photos || 5} inside to start getting requests.</p>
                            <Button className="rounded-sm" onClick={() => setEditor({ open: true, listing: null })}>
                                <Plus className="w-4 h-4 mr-2" /> List a space
                            </Button>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="grid gap-4 md:grid-cols-2">
                        {listings.map((l) => (
                            <ListingCard key={l.id} listing={l} onEdit={() => setEditor({ open: true, listing: l })}
                                onPublish={(p) => setPublished(l, p)} onArchive={() => archive(l)} onRenew={() => renew(l)} />
                        ))}
                    </div>
                )}
            </div>

            <ListingEditor state={editor} config={config} onClose={() => setEditor({ open: false, listing: null })} onSaved={load} />
        </DashboardLayout>
    );
}

function ListingCard({ listing: l, onEdit, onPublish, onArchive, onRenew }) {
    const sub = l.subscription || {};
    const subStyle = SUB_STATUS[sub.status] || SUB_STATUS.free;
    const review = l.review?.status;
    const statusBadge = l.live
        ? <Badge className="rounded-sm bg-green-600">Live</Badge>
        : l.published && review === 'pending_review'
            ? <Badge className="rounded-sm bg-amber-500">Under review</Badge>
            : l.published && review === 'rejected'
                ? <Badge variant="destructive" className="rounded-sm">Changes needed</Badge>
                : review === 'suspended'
                    ? <Badge variant="destructive" className="rounded-sm">Suspended</Badge>
                    : l.status === 'inactive'
                        ? <Badge variant="secondary" className="rounded-sm">Paused</Badge>
                        : <Badge variant="outline" className="rounded-sm">Draft</Badge>;
    return (
        <Card className="rounded-sm overflow-hidden" data-testid={`listing-${l.id}`}>
            <div className="aspect-[16/7] bg-muted relative">
                {l.photos?.[0] && <img src={l.photos[0]} alt="" className="w-full h-full object-cover" />}
                <div className="absolute top-2 left-2 flex gap-1">{statusBadge}</div>
                {l.pending_requests > 0 && (
                    <Link to="/storage/requests" className="absolute top-2 right-2">
                        <Badge className="rounded-sm bg-primary">{l.pending_requests} new request{l.pending_requests > 1 ? 's' : ''}</Badge>
                    </Link>
                )}
            </div>
            <CardHeader className="pb-2">
                <CardTitle className="font-heading text-lg">{l.name}</CardTitle>
                <p className="text-sm text-muted-foreground">
                    {TYPE_LABELS[l.asset_type]} · {MODE_LABELS[l.rental_mode] || '—'} · {l.floor_area_sqm ? `${l.floor_area_sqm} m²` : 'size not set'} · {[l.city, l.state].filter(Boolean).join(', ')}
                </p>
            </CardHeader>
            <CardContent className="space-y-3">
                <p className="text-sm font-medium">{priceLine(l)}</p>
                {['rejected', 'suspended'].includes(review) && l.review?.notes && (
                    <div className="text-xs rounded-sm border border-red-200 bg-red-50 p-2" data-testid="listing-review-notes">
                        <b>strapQ review:</b> {l.review.notes}{review === 'rejected' ? ' — edit and publish again.' : ''}
                    </div>
                )}
                {l.published && review === 'pending_review' && (
                    <p className="text-xs text-muted-foreground">We check the photos, address and your ID before businesses can see it — usually within 1 business day.</p>
                )}
                {l.missing?.length > 0 && (
                    <div className="text-xs rounded-sm border border-amber-200 bg-amber-50 dark:bg-amber-950/20 p-2 flex gap-2">
                        <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
                        <span>To publish, add: {l.missing.join(', ')}</span>
                    </div>
                )}
                {l.subscription && sub.status && <div className="flex items-center justify-between gap-2 flex-wrap rounded-sm border p-2">
                    <div className="text-xs">
                        <Badge variant="outline" className={`rounded-sm ${subStyle.tone}`}>{subStyle.label}</Badge>
                        <span className="ml-2 text-muted-foreground">
                            {sub.status === 'active' && `until ${fmtDate(sub.paid_until)}`}
                            {sub.status === 'trial' && `until ${fmtDate(sub.free_until)} · next customer ${naira(sub.monthly_fee)}`}
                            {sub.status === 'due' && `${naira(sub.monthly_fee)}/month to accept customers`}
                            {sub.status === 'free' && `then ${naira(sub.monthly_fee)}/month`}
                        </span>
                    </div>
                    {['trial', 'due', 'active'].includes(sub.status) && (
                        <Button size="sm" variant="outline" className="rounded-sm h-7" onClick={onRenew}>
                            <CreditCard className="w-3.5 h-3.5 mr-1" /> {sub.status === 'active' ? 'Pay ahead' : 'Pay month'}
                        </Button>
                    )}
                </div>}
                <div className="flex gap-2 flex-wrap">
                    <Button size="sm" variant="outline" className="rounded-sm" onClick={onEdit}>
                        <Pencil className="w-4 h-4 mr-1" /> Edit
                    </Button>
                    {l.published ? (
                        <Button size="sm" variant="outline" className="rounded-sm" onClick={() => onPublish(false)}>
                            <EyeOff className="w-4 h-4 mr-1" /> Pause
                        </Button>
                    ) : (
                        <Button size="sm" className="rounded-sm" onClick={() => onPublish(true)} disabled={l.missing?.length > 0}>
                            <Eye className="w-4 h-4 mr-1" /> Publish
                        </Button>
                    )}
                    <Button size="sm" variant="ghost" className="rounded-sm text-destructive ml-auto" onClick={onArchive}>
                        <Trash2 className="w-4 h-4" />
                    </Button>
                </div>
            </CardContent>
        </Card>
    );
}

function Field({ label, children, hint, className = '' }) {
    return (
        <div className={`space-y-1.5 ${className}`}>
            <Label>{label}</Label>
            {children}
            {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
        </div>
    );
}

function ListingEditor({ state, config, onClose, onSaved }) {
    const editing = state.listing;
    const [f, setF] = useState(EMPTY);
    const [saving, setSaving] = useState(false);
    const [missing, setMissing] = useState([]);

    useEffect(() => {
        if (state.open) { setF(toForm(editing)); setMissing(editing?.missing || []); }
    }, [state.open, editing]);

    const set = (k) => (e) => setF((p) => ({ ...p, [k]: e?.target ? e.target.value : e }));
    const minPhotos = config?.min_photos || 5;
    const fee = useMemo(() => config?.types?.find((t) => t.asset_type === f.asset_type)?.monthly_fee, [config, f.asset_type]);

    const autoArea = f.length_m && f.width_m ? Math.round(Number(f.length_m) * Number(f.width_m) * 100) / 100 : null;

    const save = async (publish) => {
        if (!f.name.trim()) return toast.error('Give your space a name');
        setSaving(true);
        try {
            const body = { ...toPayload(f) };
            if (publish !== undefined) body.publish = publish;
            if (!body.floor_area_sqm && autoArea) body.floor_area_sqm = autoArea;
            const res = editing
                ? await axios.put(`${API}/storage/listings/${editing.id}`, body)
                : await axios.post(`${API}/storage/listings`, body);
            toast.success(publish === true ? 'Submitted for review — it goes live once strapQ approves it'
                : publish === false ? 'Saved as draft' : 'Changes saved');
            setMissing(res.data.missing || []);
            onSaved();
            onClose();
        } catch (error) {
            const d = error?.response?.data?.detail;
            if (d?.code === 'listing_incomplete') setMissing(d.missing || []);
            toast.error(apiError(error, 'Could not save listing'));
        } finally {
            setSaving(false);
        }
    };

    const toggleIn = (key, value, on) => setF((p) => ({
        ...p, [key]: on ? [...new Set([...(p[key] || []), value])] : (p[key] || []).filter((x) => x !== value),
    }));
    const [locating, setLocating] = useState(false);
    const useCurrentLocation = () => {
        if (!navigator.geolocation) { toast.error('Location is not available in this browser'); return; }
        setLocating(true);
        navigator.geolocation.getCurrentPosition(
            (pos) => {
                setF((p) => ({ ...p, lat: Number(pos.coords.latitude.toFixed(6)), lng: Number(pos.coords.longitude.toFixed(6)) }));
                setLocating(false);
                toast.success('Location pinned — add a landmark or street to help renters find it');
            },
            () => { setLocating(false); toast.error('Could not get your location. Allow location access or type the address.'); },
            { enableHighAccuracy: true, timeout: 15000 },
        );
    };

    return (
        <Dialog open={state.open} onOpenChange={(o) => !o && onClose()}>
            <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle className="font-heading">{editing ? `Edit ${editing.name}` : 'List a storage space'}</DialogTitle>
                    <DialogDescription>Listing is free. Complete every section and take at least {minPhotos} photos of the outside and {minPhotos} of the inside with your camera.</DialogDescription>
                </DialogHeader>

                <div className="space-y-6 mt-2">
                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">About the space</h3>
                        <Field label="Name *"><Input value={f.name} onChange={set('name')} placeholder="e.g. Ikeja Dry Warehouse" className="rounded-sm" data-testid="listing-name" /></Field>
                        <div className="grid gap-3 sm:grid-cols-2">
                            <Field label="Type *" hint={fee ? `Subscription after your first customer: ${naira(fee)}/month` : undefined}>
                                <Select value={f.asset_type} onValueChange={set('asset_type')}>
                                    <SelectTrigger className="rounded-sm"><SelectValue /></SelectTrigger>
                                    <SelectContent>
                                        {Object.entries(TYPE_LABELS).map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                                    </SelectContent>
                                </Select>
                            </Field>
                            <Field label="How do you rent it? *">
                                <Select value={f.rental_mode} onValueChange={set('rental_mode')}>
                                    <SelectTrigger className="rounded-sm"><SelectValue /></SelectTrigger>
                                    <SelectContent>
                                        <SelectItem value="full">Whole space (one customer)</SelectItem>
                                        <SelectItem value="shared_slot">Shared — rent by m² (several customers)</SelectItem>
                                    </SelectContent>
                                </Select>
                            </Field>
                        </div>
                        <Field label="Description *" hint="Security, access hours, power, loading, what goods you accept — at least 30 characters.">
                            <Textarea rows={4} value={f.description} onChange={set('description')} className="rounded-sm" data-testid="listing-description" />
                        </Field>
                    </section>

                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">Location</h3>
                        <div className="flex flex-wrap items-center gap-2">
                            <Button type="button" variant="outline" size="sm" className="rounded-sm" onClick={useCurrentLocation} disabled={locating} data-testid="use-current-location">
                                {locating ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <LocateFixed className="w-4 h-4 mr-1" />} Use my current location
                            </Button>
                            {f.lat != null && (
                                <span className="text-xs text-emerald-700">📍 Pinned {f.lat}, {f.lng}
                                    <button type="button" className="ml-2 underline text-muted-foreground" onClick={() => setF((p) => ({ ...p, lat: null, lng: null }))}>clear</button>
                                </span>
                            )}
                        </div>
                        <Field label={f.lat != null ? 'Address / landmark' : 'Address *'} hint="Stand at the site and tap 'Use my current location', or type the address. Only shared with a renter after they pay.">
                            <Input value={f.address} onChange={set('address')} className="rounded-sm" />
                        </Field>
                        <div className="grid gap-3 sm:grid-cols-2">
                            <Field label="City / area *"><Input value={f.city} onChange={set('city')} className="rounded-sm" /></Field>
                            <Field label="State *">
                                <Select value={f.state} onValueChange={set('state')}>
                                    <SelectTrigger className="rounded-sm"><SelectValue placeholder="Select state" /></SelectTrigger>
                                    <SelectContent>
                                        {NIGERIAN_STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
                                    </SelectContent>
                                </Select>
                            </Field>
                        </div>
                    </section>

                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">Size & capacity</h3>
                        <div className="grid gap-3 grid-cols-2 sm:grid-cols-4">
                            <Field label="Length (m)"><Input type="number" min="0" value={f.length_m} onChange={set('length_m')} className="rounded-sm" /></Field>
                            <Field label="Width (m)"><Input type="number" min="0" value={f.width_m} onChange={set('width_m')} className="rounded-sm" /></Field>
                            <Field label="Height (m)"><Input type="number" min="0" value={f.height_m} onChange={set('height_m')} className="rounded-sm" /></Field>
                            <Field label="Max load (tonnes)"><Input type="number" min="0" value={f.capacity_mt} onChange={set('capacity_mt')} className="rounded-sm" /></Field>
                        </div>
                        <Field label="Floor area (m²) *" hint={autoArea ? `Length × width = ${autoArea} m²` : 'Usable floor space'}>
                            <Input type="number" min="0" value={f.floor_area_sqm} placeholder={autoArea ? String(autoArea) : ''}
                                onChange={set('floor_area_sqm')} className="rounded-sm" data-testid="listing-area" />
                        </Field>
                    </section>

                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">Price (paid to you directly)</h3>
                        <div className="grid gap-3 sm:grid-cols-2">
                            {f.rental_mode === 'full' ? (
                                <Field label="Price per month (₦) *">
                                    <Input type="number" min="0" value={f.price_per_month} onChange={set('price_per_month')} className="rounded-sm" data-testid="listing-price" />
                                </Field>
                            ) : (
                                <Field label="Price per m² per month (₦) *">
                                    <Input type="number" min="0" value={f.price_per_slot} onChange={set('price_per_slot')} className="rounded-sm" data-testid="listing-price" />
                                </Field>
                            )}
                            <Field label="Minimum rental (days)">
                                <Input type="number" min="1" value={f.min_booking_days} onChange={set('min_booking_days')} className="rounded-sm" />
                            </Field>
                        </div>
                    </section>

                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">Goods you accept</h3>
                        <div className="grid gap-3 sm:grid-cols-2">
                            <Field label="Category *">
                                <Select value={f.storage_category} onValueChange={set('storage_category')}>
                                    <SelectTrigger className="rounded-sm"><SelectValue /></SelectTrigger>
                                    <SelectContent>
                                        {Object.entries(CATEGORY_LABELS).map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                                    </SelectContent>
                                </Select>
                            </Field>
                            <Field label="Perishable? *">
                                <Select value={f.perishable_type} onValueChange={set('perishable_type')}>
                                    <SelectTrigger className="rounded-sm"><SelectValue /></SelectTrigger>
                                    <SelectContent>
                                        {Object.entries(PERISHABLE_LABELS).map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                                    </SelectContent>
                                </Select>
                            </Field>
                        </div>
                        {needsTemp(f) && (
                            <div className="grid gap-3 grid-cols-2">
                                <Field label="Min temperature (°C) *"><Input type="number" value={f.temp_min_c} onChange={set('temp_min_c')} className="rounded-sm" /></Field>
                                <Field label="Max temperature (°C) *"><Input type="number" value={f.temp_max_c} onChange={set('temp_max_c')} className="rounded-sm" /></Field>
                            </div>
                        )}
                        <Field label="Example items (comma-separated)">
                            <Input value={f.allowed_items} onChange={set('allowed_items')} placeholder="Rice, electronics, cartons" className="rounded-sm" />
                        </Field>
                    </section>

                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">Storage type * <span className="font-normal text-muted-foreground">(pick all that apply)</span></h3>
                        <div className="grid gap-2 sm:grid-cols-2">
                            {(config?.storage_types || []).map((z) => (
                                <label key={z.value} className={`flex items-start gap-2 rounded-sm border p-2 cursor-pointer ${f.storage_types.includes(z.value) ? 'border-primary bg-primary/5' : ''}`} data-testid={`zone-${z.value}`}>
                                    <Checkbox checked={f.storage_types.includes(z.value)} onCheckedChange={(v) => toggleIn('storage_types', z.value, !!v)} className="mt-0.5" />
                                    <span className="text-sm"><span className="font-medium">{z.label}</span><span className="block text-xs text-muted-foreground">{z.hint}</span></span>
                                </label>
                            ))}
                        </div>
                    </section>

                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">Facilities on site</h3>
                        <div className="grid gap-2 grid-cols-1 sm:grid-cols-2">
                            {(config?.facilities || []).map((fac) => (
                                <label key={fac.value} className="flex items-center gap-2 text-sm cursor-pointer" data-testid={`facility-${fac.value}`}>
                                    <Checkbox checked={f.facilities.includes(fac.value)} onCheckedChange={(v) => toggleIn('facilities', fac.value, !!v)} />
                                    {fac.label}
                                </label>
                            ))}
                        </div>
                    </section>

                    <section className="space-y-3">
                        <h3 className="text-sm font-semibold">Vehicle access * <span className="font-normal text-muted-foreground">(which vehicles can reach the site)</span></h3>
                        <VehicleTypePicker multiple compact value={f.vehicle_access} onChange={(v) => setF((p) => ({ ...p, vehicle_access: v }))} />
                    </section>

                    <section className="space-y-4">
                        <h3 className="text-sm font-semibold">Photos * — taken with your camera at the site</h3>
                        <div>
                            <p className="text-sm font-medium mb-1">Outside (at least {minPhotos})</p>
                            <p className="text-xs text-muted-foreground mb-2">Gate, building front, access road, signage.</p>
                            <CameraPhotoGrid label="outside" photos={f.photos_outside} min={minPhotos} onChange={(photos_outside) => setF((p) => ({ ...p, photos_outside }))} />
                        </div>
                        <div>
                            <p className="text-sm font-medium mb-1">Inside (at least {minPhotos})</p>
                            <p className="text-xs text-muted-foreground mb-2">Floor space, racks, cold rooms, loading bay.</p>
                            <CameraPhotoGrid label="inside" photos={f.photos_inside} min={minPhotos} onChange={(photos_inside) => setF((p) => ({ ...p, photos_inside }))} />
                        </div>
                    </section>

                    {missing.length > 0 && (
                        <div className="text-sm rounded-sm border border-amber-200 bg-amber-50 dark:bg-amber-950/20 p-3">
                            <p className="font-medium mb-1">Still needed to publish:</p>
                            <p className="text-muted-foreground">{missing.join(', ')}</p>
                        </div>
                    )}

                    <div className="flex gap-2 justify-end sticky bottom-0 bg-background py-2 border-t">
                        {editing?.published ? (
                            <Button className="rounded-sm" onClick={() => save(undefined)} disabled={saving} data-testid="publish-listing-btn">
                                {saving && <Loader2 className="w-4 h-4 mr-2 animate-spin" />} Save changes
                            </Button>
                        ) : (
                            <>
                                <Button variant="outline" className="rounded-sm" onClick={() => save(false)} disabled={saving}>
                                    Save draft
                                </Button>
                                <Button className="rounded-sm" onClick={() => save(true)} disabled={saving} data-testid="publish-listing-btn">
                                    {saving && <Loader2 className="w-4 h-4 mr-2 animate-spin" />} Publish
                                </Button>
                            </>
                        )}
                    </div>
                </div>
            </DialogContent>
        </Dialog>
    );
}
