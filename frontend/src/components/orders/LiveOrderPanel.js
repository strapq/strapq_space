import { useCallback, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import L from 'leaflet';
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { Phone, Star, Banknote, Landmark, Truck, Navigation, Clock, Copy, Share2, Eye, EyeOff, Loader2, ShieldCheck, RefreshCw, UserCheck, Link2 } from 'lucide-react';
import { OrderChat } from '@/components/orders/OrderChat';
import { VehicleDetails } from '@/components/VehicleDetails';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const CLOSED = ['delivered', 'completed', 'cancelled'];
const FUEL = { petrol: 'Petrol', diesel: 'Diesel', cng: 'CNG', electric: 'Electric', hybrid: 'Hybrid', other: 'Other fuel' };

const dot = (color, label) => L.divIcon({
    className: 'live-marker',
    html: `<div style="background:${color};color:#fff;width:30px;height:30px;border-radius:50%;border:3px solid #fff;box-shadow:0 2px 8px rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center;font:700 12px sans-serif">${label}</div>`,
    iconSize: [30, 30], iconAnchor: [15, 15], popupAnchor: [0, -15],
});
const ICONS = { pickup: dot('#059669', 'A'), dropoff: dot('#DC2626', 'B'), driver: dot('#2563EB', '🛵') };

/** Who receives it: the code (sender receiving it / on-platform recipient) or the tracker link to share. */
function RecipientBox({ live, orderId, onRotated }) {
    const [code, setCode] = useState(null);
    const [loadingCode, setLoadingCode] = useState(false);
    const [rotating, setRotating] = useState(false);
    const mode = live.recipient_mode;
    const isSender = live.my_role === 'sender' || live.my_role === 'admin';
    if (live.my_role === 'driver' || !live.driver) return null;

    const toggleCode = async () => {
        if (code) { setCode(null); return; }
        setLoadingCode(true);
        try {
            const res = await axios.get(`${API}/orders/${orderId}/delivery-code`);
            setCode(res.data.code ? { value: res.data.code } : { error: res.data.detail || `Code ${res.data.status}` });
        } catch (e) {
            const d = e.response?.data?.detail;
            setCode({ error: typeof d === 'string' ? d : 'Could not load the code' });
        } finally {
            setLoadingCode(false);
        }
    };

    const url = live.recipient_tracker?.url;
    const shareText = `Your delivery is on the way. Track it and get your delivery code here: ${url} (enter the last 4 digits of your phone number).`;
    const copy = async () => {
        try { await navigator.clipboard.writeText(shareText); toast.success('Link copied — send it to your recipient'); }
        catch { toast.error('Copy failed — long-press the link to copy it'); }
    };
    const share = async () => {
        if (navigator.share) { try { await navigator.share({ title: 'Track your delivery', text: shareText }); } catch { /* cancelled */ } }
        else copy();
    };
    const rotate = async () => {
        if (!window.confirm('Create a new link? The old link stops working immediately.')) return;
        setRotating(true);
        try {
            await axios.post(`${API}/orders/${orderId}/recipient-tracker`, { rotate: true });
            toast.success('New link created');
            onRotated?.();
        } catch (e) {
            const d = e.response?.data?.detail;
            toast.error(typeof d === 'string' ? d : d?.message || 'Could not create a new link');
        } finally {
            setRotating(false);
        }
    };

    const codeBox = live.can_view_code && (
        <div className="flex items-center gap-3 flex-wrap">
            {code?.value && <span className="font-mono text-2xl font-bold tracking-[0.3em] text-emerald-700" data-testid="live-delivery-code">{code.value}</span>}
            {code?.error && <span className="text-xs text-red-600">{code.error}</span>}
            <Button size="sm" variant={code?.value ? 'outline' : 'default'} onClick={toggleCode} disabled={loadingCode} data-testid="live-show-code">
                {loadingCode ? <Loader2 className="w-4 h-4 animate-spin" /> : code?.value ? <><EyeOff className="w-4 h-4 mr-1" /> Hide</> : <><Eye className="w-4 h-4 mr-1" /> Show code</>}
            </Button>
        </div>
    );

    return (
        <div className="rounded-lg border p-4 space-y-3" data-testid="recipient-box">
            {(mode === 'self' && isSender) || live.my_role === 'recipient' ? (
                <>
                    <p className="text-sm font-medium flex items-center gap-2"><UserCheck className="w-4 h-4 text-emerald-600" /> You're receiving this delivery</p>
                    {codeBox}
                    <p className="text-xs text-muted-foreground flex items-start gap-1.5"><ShieldCheck className="w-3.5 h-3.5 mt-px shrink-0" />
                        Give the code to the driver only after you have checked and received your items — that's what completes the delivery.</p>
                </>
            ) : mode === 'off_platform' && isSender ? (
                <>
                    <p className="text-sm font-medium flex items-center gap-2"><Link2 className="w-4 h-4 text-primary" /> Recipient tracking link</p>
                    {url ? (
                        <>
                            <code className="block text-xs bg-muted rounded px-2 py-1.5 break-all" data-testid="recipient-tracker-url">{url}</code>
                            <div className="flex flex-wrap gap-2">
                                <Button size="sm" onClick={share} data-testid="share-tracker"><Share2 className="w-4 h-4 mr-1" /> Share with recipient</Button>
                                <Button size="sm" variant="outline" onClick={copy}><Copy className="w-4 h-4 mr-1" /> Copy</Button>
                                <Button size="sm" variant="ghost" onClick={rotate} disabled={rotating}><RefreshCw className="w-4 h-4 mr-1" /> New link</Button>
                            </div>
                            <p className="text-xs text-muted-foreground">They open it and enter the last 4 digits of their phone number to see the driver, the map and their delivery code. It closes once the delivery is confirmed.</p>
                        </>
                    ) : <p className="text-xs text-muted-foreground">The link appears here once a driver accepts.</p>}
                    {live.can_view_code && (
                        <details className="text-xs">
                            <summary className="cursor-pointer text-muted-foreground">Recipient can't open the link? Show their code</summary>
                            <div className="mt-2">{codeBox}</div>
                        </details>
                    )}
                </>
            ) : mode === 'on_platform' && isSender ? (
                <p className="text-sm text-muted-foreground flex items-center gap-2"><UserCheck className="w-4 h-4 text-emerald-600" />
                    Your recipient is on strapQ — they track this delivery and see their code in their app.</p>
            ) : mode === 'email_only' && isSender ? (
                <>
                    <p className="text-sm text-muted-foreground">The delivery code was emailed to your recipient.</p>
                    {codeBox}
                </>
            ) : null}
        </div>
    );
}

function FitTo({ points }) {
    const map = useMap();
    const key = points.map((p) => p.join(',')).join('|');
    useEffect(() => {
        if (points.length === 1) map.setView(points[0], 15);
        else if (points.length > 1) map.fitBounds(points, { padding: [40, 40], maxZoom: 16 });
    }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
    return null;
}

/**
 * Live order panel for the people on the order (sender / their team, driver, recipient):
 * map with the driver's position, driver contact, how the driver is paid (cash / transfer,
 * changeable by the sender until delivery) and the order chat.
 * Renders nothing for visitors who aren't on the order (403) — they see the public tracking page.
 */
export function LiveOrderPanel({ orderId, onChanged }) {
    const [live, setLive] = useState(null);
    const [denied, setDenied] = useState(false);
    const [savingPay, setSavingPay] = useState(false);

    const load = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/orders/${orderId}/live`);
            setLive(res.data);
        } catch (e) {
            if ([401, 403, 404].includes(e.response?.status)) setDenied(true);
        }
    }, [orderId]);

    useEffect(() => { load(); }, [load]);
    useEffect(() => {
        if (!live || CLOSED.includes(live.status)) return undefined;
        const ms = Math.min(30, Math.max(8, Number(live.poll_interval) || 15)) * 1000;
        const id = setInterval(() => { if (!document.hidden) load(); }, ms);
        return () => clearInterval(id);
    }, [live, load]);

    const points = useMemo(() => {
        if (!live) return [];
        const out = [];
        const toPickup = live.leg === 'to_pickup' && live.location?.lat != null;
        if (live.pickup?.lat != null) out.push([live.pickup.lat, live.pickup.lng]);
        // While the driver is coming to the pickup, frame just the driver + pickup
        if (!toPickup && live.delivery?.lat != null) out.push([live.delivery.lat, live.delivery.lng]);
        if (live.location?.lat != null) out.push([live.location.lat, live.location.lng]);
        return out;
    }, [live]);

    if (denied || !live) return null;

    const setMethod = async (method) => {
        if (method === live.payment.method) return;
        setSavingPay(true);
        try {
            await axios.put(`${API}/orders/${orderId}/payment-method`, { payment_method: method });
            setLive({ ...live, payment: { ...live.payment, method } });
            toast.success(method === 'cash' ? 'The driver will be paid in cash' : 'The driver will be paid by bank transfer');
            onChanged?.();
        } catch (e) {
            const d = e.response?.data?.detail;
            toast.error(typeof d === 'string' ? d : 'Could not change the payment method');
        } finally {
            setSavingPay(false);
        }
    };

    const confirmUpfront = async () => {
        setSavingPay(true);
        try {
            await axios.post(`${API}/orders/${orderId}/upfront-received`);
            toast.success('Upfront payment confirmed');
            load();
            onChanged?.();
        } catch (e) {
            const d = e.response?.data?.detail;
            toast.error(typeof d === 'string' ? d : 'Could not confirm the upfront payment');
        } finally {
            setSavingPay(false);
        }
    };

    const fee = Number(live.payment?.delivery_fee || 0).toLocaleString('en-NG');
    const lastSeen = live.location?.timestamp ? new Date(live.location.timestamp) : null;

    return (
        <div className="space-y-4 mb-6" data-testid="live-order-panel">
            {/* Map */}
            {points.length > 0 && (
                <div className="rounded-lg overflow-hidden border h-72 relative z-0">
                    <MapContainer center={points[0]} zoom={13} className="h-full w-full" scrollWheelZoom={false}>
                        <TileLayer attribution='&copy; OpenStreetMap' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                        {live.pickup?.lat != null && <Marker position={[live.pickup.lat, live.pickup.lng]} icon={ICONS.pickup}><Popup>Pickup: {live.pickup.address || live.pickup.city}</Popup></Marker>}
                        {live.delivery?.lat != null && <Marker position={[live.delivery.lat, live.delivery.lng]} icon={ICONS.dropoff}><Popup>Drop-off: {live.delivery.address || live.delivery.city}</Popup></Marker>}
                        {live.location?.lat != null && <Marker position={[live.location.lat, live.location.lng]} icon={ICONS.driver}><Popup>{live.driver?.name || 'Driver'}</Popup></Marker>}
                        <FitTo points={points} />
                    </MapContainer>
                </div>
            )}
            {live.location && (
                <div className="flex flex-wrap items-center gap-3 text-sm" data-testid="live-leg">
                    <span className="font-medium">
                        {live.leg === 'to_pickup'
                            ? (live.my_role === 'driver' ? 'Head to the pickup' : 'Driver is on the way to the pickup')
                            : (live.my_role === 'driver' ? 'Head to the drop-off' : 'Picked up — on the way to the drop-off')}
                    </span>
                    {live.location.distance_km != null && <Badge variant="outline"><Navigation className="w-3 h-3 mr-1" /> {Number(live.location.distance_km).toFixed(1)} km away</Badge>}
                    {live.location.eta_minutes != null && <Badge variant="outline"><Clock className="w-3 h-3 mr-1" /> ~{live.location.eta_minutes} min</Badge>}
                    {lastSeen && <span className="text-xs text-muted-foreground">GPS updated {lastSeen.toLocaleTimeString()}</span>}
                </div>
            )}
            {live.driver && !live.location && !['delivered', 'completed', 'cancelled'].includes(live.status) && (
                <p className="text-xs text-muted-foreground">Waiting for the driver's first GPS update…</p>
            )}

            <div className="grid md:grid-cols-2 gap-4">
                {/* Driver */}
                <div className="rounded-lg border p-4">
                    <p className="text-xs text-muted-foreground mb-2">{live.my_role === 'driver' ? 'Sender' : 'Your driver'}</p>
                    {live.my_role === 'driver' ? (
                        <div className="flex items-center justify-between gap-3">
                            <div>
                                <p className="font-medium">{live.sender?.name}</p>
                                {live.recipient?.name && <p className="text-xs text-muted-foreground">Recipient: {live.recipient.name} {live.recipient.phone ? `· ${live.recipient.phone}` : ''}</p>}
                            </div>
                            {live.sender?.phone && <a href={`tel:${live.sender.phone}`}><Button size="sm" variant="outline"><Phone className="w-4 h-4 mr-1" /> Call</Button></a>}
                        </div>
                    ) : live.driver ? (
                        <div className="flex items-center justify-between gap-3">
                            <div className="flex items-center gap-3">
                                {live.driver.photo_url
                                    ? <img src={live.driver.photo_url} alt="" className="w-12 h-12 rounded-lg object-cover" />
                                    : <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center"><Truck className="w-5 h-5 text-primary" /></div>}
                                <div>
                                    <p className="font-medium flex items-center gap-1">{live.driver.name}
                                        {live.driver.rating > 0 && <span className="text-xs text-amber-600 flex items-center"><Star className="w-3 h-3 fill-amber-400 text-amber-400 ml-1" />{Number(live.driver.rating).toFixed(1)}</span>}
                                    </p>
                                    {live.driver.details ? <VehicleDetails vehicle={live.driver.details} className="mt-0.5" /> : (
                                        <>
                                            <p className="text-xs text-muted-foreground">{[live.driver.vehicle, live.driver.vehicle_type, FUEL[live.driver.fuel_type]].filter(Boolean).join(' · ')}</p>
                                            {live.driver.plate && <p className="text-xs font-mono">{live.driver.plate}</p>}
                                        </>
                                    )}
                                </div>
                            </div>
                            {live.driver.phone && <a href={`tel:${live.driver.phone}`}><Button size="sm" variant="outline" data-testid="call-driver"><Phone className="w-4 h-4 mr-1" /> Call</Button></a>}
                        </div>
                    ) : (
                        <p className="text-sm text-muted-foreground">Waiting for a driver to accept…</p>
                    )}
                </div>

                {/* Payment method */}
                <div className="rounded-lg border p-4">
                    <p className="text-xs text-muted-foreground mb-2">How the driver is paid · ₦{fee}</p>
                    {live.payment.can_change ? (
                        <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Payment method" data-testid="live-payment-toggle">
                            {[['cash', 'Cash', Banknote], ['transfer', 'Bank transfer', Landmark]].map(([m, label, Icon]) => (
                                <button key={m} type="button" disabled={savingPay} onClick={() => setMethod(m)} role="radio" aria-checked={live.payment.method === m}
                                    className={`rounded-lg border-2 px-3 py-2 text-sm flex items-center gap-2 ${live.payment.method === m ? 'border-primary bg-primary/5 font-medium' : 'border-border hover:border-primary/40'}`}>
                                    <Icon className="w-4 h-4" /> {label}
                                </button>
                            ))}
                        </div>
                    ) : (
                        <p className="text-sm font-medium flex items-center gap-2">
                            {live.payment.method === 'cash' ? <Banknote className="w-4 h-4" /> : <Landmark className="w-4 h-4" />}
                            {live.payment.method === 'cash' ? 'Cash' : 'Bank transfer'}
                        </p>
                    )}
                    {live.payment.upfront_required && (
                        <div className={`mt-3 rounded-md border px-3 py-2 text-xs ${live.payment.upfront_paid ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-amber-200 bg-amber-50 text-amber-900'}`}
                            data-testid="live-upfront">
                            <p className="font-medium">
                                Upfront: {live.payment.upfront_percent}% · ₦{Number(live.payment.upfront_amount || 0).toLocaleString('en-NG')}
                                {live.payment.upfront_paid ? ' — received ✓' : ' — before pickup'}
                            </p>
                            {!live.payment.upfront_paid && (
                                <p className="mt-0.5">
                                    {live.my_role === 'driver'
                                        ? 'Confirm once the sender has paid you the upfront amount.'
                                        : `Pay this to the driver before pickup; the remaining ₦${(Number(live.payment.delivery_fee || 0) - Number(live.payment.upfront_amount || 0)).toLocaleString('en-NG')} on delivery.`}
                                </p>
                            )}
                            {live.payment.can_confirm_upfront && (
                                <Button size="sm" className="mt-2 h-8 rounded-sm" disabled={savingPay} onClick={confirmUpfront} data-testid="confirm-upfront-btn">
                                    I've received the upfront payment
                                </Button>
                            )}
                        </div>
                    )}
                    <p className="text-[11px] text-muted-foreground mt-2">
                        {live.my_role === 'driver' ? 'Collect this from the sender as agreed.' : 'Pay the driver directly once the price is agreed. You can switch until delivery.'}
                    </p>
                </div>
            </div>

            <RecipientBox live={live} orderId={orderId} onRotated={load} />

            {live.chat?.enabled && <OrderChat orderId={orderId} role={live.my_role === 'admin' ? 'sender' : live.my_role} />}
        </div>
    );
}

export default LiveOrderPanel;

