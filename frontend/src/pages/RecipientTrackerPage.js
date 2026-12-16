import { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import L from 'leaflet';
import { MapContainer, TileLayer, Marker, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { Package, Lock, Loader2, Phone, CheckCircle2, ShieldCheck, Truck, Clock, Navigation, AlertCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent } from '@/components/ui/card';
import { VehicleDetails } from '@/components/VehicleDetails';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const STATUS = {
    matched: ['Driver assigned — heading to pickup', 25],
    dispatched: ['Finding a driver', 10],
    in_transit: ['On the way to you', 70],
};
const dot = (bg, label) => L.divIcon({
    className: 'rt-marker',
    html: `<div style="background:${bg};color:#fff;width:30px;height:30px;border-radius:50%;border:3px solid #fff;box-shadow:0 2px 8px rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center;font:700 12px sans-serif">${label}</div>`,
    iconSize: [30, 30], iconAnchor: [15, 15],
});
const ICONS = { you: dot('#DC2626', '📍'), driver: dot('#2563EB', '🛵') };

function Fit({ points }) {
    const map = useMap();
    const key = points.map((p) => p.join(',')).join('|');
    useEffect(() => {
        if (points.length === 1) map.setView(points[0], 15);
        else if (points.length > 1) map.fitBounds(points, { padding: [40, 40], maxZoom: 16 });
    }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
    return null;
}

/**
 * Public tracker for a recipient who isn't on strapQ (/r/:token). The sender shares the link
 * once a driver accepts; the recipient unlocks it with the last 4 digits of their phone number.
 * Shows the driver, live position and the delivery code; closes when the delivery is confirmed.
 */
export default function RecipientTrackerPage() {
    const { token } = useParams();
    const storeKey = `strapq_rt_${token}`;
    const [state, setState] = useState(null);       // locked | open | closed | invalid
    const [meta, setMeta] = useState(null);
    const [live, setLive] = useState(null);
    const [digits, setDigits] = useState('');
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);

    const loadLive = useCallback(async (access) => {
        try {
            const res = await axios.get(`${API}/r/${token}/live`, { headers: { 'X-Recipient-Access': access } });
            if (res.data.state === 'closed') { setMeta(res.data); setState('closed'); sessionStorage.removeItem(storeKey); return; }
            setLive(res.data);
            setState('open');
        } catch (e) {
            if (e.response?.status === 401) { sessionStorage.removeItem(storeKey); setState('locked'); }
            else if (e.response?.status === 404) setState('invalid');
        }
    }, [token, storeKey]);

    useEffect(() => {
        (async () => {
            try {
                const res = await axios.get(`${API}/r/${token}`);
                setMeta(res.data);
                if (res.data.state === 'closed') { setState('closed'); return; }
                const saved = sessionStorage.getItem(storeKey);
                if (saved) await loadLive(saved); else setState('locked');
            } catch (e) {
                setState('invalid');
            }
        })();
    }, [token, storeKey, loadLive]);

    useEffect(() => {
        if (state !== 'open') return undefined;
        const access = sessionStorage.getItem(storeKey);
        const ms = Math.min(30, Math.max(10, Number(live?.poll_interval) || 15)) * 1000;
        const id = setInterval(() => { if (!document.hidden && access) loadLive(access); }, ms);
        return () => clearInterval(id);
    }, [state, live?.poll_interval, storeKey, loadLive]);

    const unlock = async (e) => {
        e.preventDefault();
        setError('');
        setBusy(true);
        try {
            const res = await axios.post(`${API}/r/${token}/unlock`, { last4: digits });
            if (res.data.state === 'closed') { setMeta(res.data); setState('closed'); return; }
            sessionStorage.setItem(storeKey, res.data.access_token);
            await loadLive(res.data.access_token);
        } catch (err) {
            const d = err.response?.data?.detail;
            setError(typeof d === 'string' ? d : d?.message || 'Could not unlock — try again');
            setDigits('');
        } finally {
            setBusy(false);
        }
    };

    const points = useMemo(() => {
        const out = [];
        if (live?.delivery?.lat != null) out.push([live.delivery.lat, live.delivery.lng]);
        if (live?.location?.lat != null) out.push([live.location.lat, live.location.lng]);
        return out;
    }, [live]);

    const shell = (children) => (
        <div className="min-h-screen bg-muted/30">
            <header className="bg-background border-b">
                <div className="max-w-lg mx-auto px-4 py-3 flex items-center gap-2">
                    <div className="w-8 h-8 bg-primary rounded-sm flex items-center justify-center"><Package className="w-5 h-5 text-primary-foreground" /></div>
                    <span className="font-heading font-bold text-lg">strapQ</span>
                    <span className="text-xs text-muted-foreground ml-auto">Delivery tracker</span>
                </div>
            </header>
            <main className="max-w-lg mx-auto px-4 py-6 space-y-4">{children}</main>
        </div>
    );

    if (!state) return shell(<div className="flex justify-center py-16"><Loader2 className="w-6 h-6 animate-spin text-muted-foreground" /></div>);

    if (state === 'invalid') {
        return shell(
            <Card><CardContent className="py-10 text-center space-y-2">
                <AlertCircle className="w-10 h-10 text-red-500 mx-auto" />
                <p className="font-semibold">This tracking link isn't valid</p>
                <p className="text-sm text-muted-foreground">Ask the sender to share the link again.</p>
            </CardContent></Card>,
        );
    }

    if (state === 'closed') {
        const cancelled = meta?.status === 'cancelled';
        return shell(
            <Card data-testid="tracker-closed"><CardContent className="py-10 text-center space-y-2">
                {cancelled ? <AlertCircle className="w-12 h-12 text-amber-500 mx-auto" /> : <CheckCircle2 className="w-12 h-12 text-emerald-600 mx-auto" />}
                <p className="font-heading font-bold text-xl">{cancelled ? 'Delivery cancelled' : 'Delivered'}</p>
                <p className="text-sm text-muted-foreground">{meta?.message}</p>
                {meta?.delivered_at && <p className="text-xs text-muted-foreground">{new Date(meta.delivered_at).toLocaleString()}</p>}
            </CardContent></Card>,
        );
    }

    if (state === 'locked') {
        return shell(
            <Card><CardContent className="py-8 space-y-4">
                <div className="text-center space-y-1">
                    <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center mx-auto"><Lock className="w-6 h-6 text-primary" /></div>
                    <p className="font-heading font-bold text-lg">{meta?.sender_name || 'Someone'} is sending you a package</p>
                    <p className="text-sm text-muted-foreground">{meta?.hint || 'Enter the last 4 digits of your phone number.'}</p>
                </div>
                <form onSubmit={unlock} className="space-y-3">
                    <Input
                        value={digits}
                        onChange={(e) => setDigits(e.target.value.replace(/\D/g, '').slice(0, 4))}
                        inputMode="numeric"
                        autoComplete="off"
                        placeholder="• • • •"
                        className="text-center text-2xl tracking-[0.6em] h-14 font-mono"
                        aria-label="Last 4 digits of your phone number"
                        data-testid="tracker-last4"
                    />
                    {error && <p className="text-sm text-red-600 text-center" data-testid="tracker-error">{error}</p>}
                    <Button type="submit" className="w-full h-11" disabled={busy || digits.length !== 4} data-testid="tracker-unlock">
                        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Track my delivery'}
                    </Button>
                </form>
                <p className="text-[11px] text-muted-foreground text-center">5 wrong tries lock the link for 15 minutes.</p>
            </CardContent></Card>,
        );
    }

    const [label, pct] = live.leg === 'to_pickup'
        ? ['Driver is collecting your package', 30]
        : (STATUS[live.status] || ['In progress', 40]);
    return shell(
        <>
            <Card><CardContent className="py-4 space-y-3">
                <div className="flex items-center justify-between">
                    <p className="font-semibold">{label}</p>
                    <code className="text-xs bg-muted px-1.5 py-0.5 rounded">{live.tracking_code}</code>
                </div>
                <div className="h-2 bg-muted rounded-full overflow-hidden"><div className="h-full bg-primary transition-all" style={{ width: `${pct}%` }} /></div>
                <p className="text-xs text-muted-foreground">From {live.sender_name}{live.pickup_city ? ` (${live.pickup_city})` : ''} to {live.delivery?.address || live.delivery?.city}</p>
                {live.location && (
                    <div className="flex gap-2 flex-wrap text-xs">
                        {live.location.eta_minutes != null && <span className="rounded-full border px-2 py-0.5 flex items-center gap-1"><Clock className="w-3 h-3" /> ~{live.location.eta_minutes} min</span>}
                        {live.location.distance_km != null && <span className="rounded-full border px-2 py-0.5 flex items-center gap-1"><Navigation className="w-3 h-3" /> {Number(live.location.distance_km).toFixed(1)} km away</span>}
                    </div>
                )}
            </CardContent></Card>

            {points.length > 0 && (
                <div className="rounded-lg overflow-hidden border h-64 relative z-0">
                    <MapContainer center={points[0]} zoom={13} className="h-full w-full" scrollWheelZoom={false}>
                        <TileLayer attribution="&copy; OpenStreetMap" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                        {live.delivery?.lat != null && <Marker position={[live.delivery.lat, live.delivery.lng]} icon={ICONS.you} />}
                        {live.location?.lat != null && <Marker position={[live.location.lat, live.location.lng]} icon={ICONS.driver} />}
                        <Fit points={points} />
                    </MapContainer>
                </div>
            )}

            {live.driver && (
                <Card><CardContent className="py-4 flex items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                        {live.driver.photo_url
                            ? <img src={live.driver.photo_url} alt="" className="w-12 h-12 rounded-lg object-cover" />
                            : <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center"><Truck className="w-5 h-5 text-primary" /></div>}
                        <div>
                            <p className="font-medium">{live.driver.name}</p>
                            <p className="text-xs text-muted-foreground">{[live.driver.vehicle, live.driver.vehicle_type].filter(Boolean).join(' · ')}</p>
                            {live.driver.plate && <p className="text-xs font-mono">{live.driver.plate}</p>}
                                {live.driver.details && <VehicleDetails vehicle={live.driver.details} compact className="mt-1" />}
                        </div>
                    </div>
                    {live.driver.phone && <a href={`tel:${live.driver.phone}`}><Button size="sm" variant="outline"><Phone className="w-4 h-4 mr-1" /> Call</Button></a>}
                </CardContent></Card>
            )}

            {live.delivery_code && (
                <Card className="border-emerald-200 bg-emerald-50/60" data-testid="tracker-code"><CardContent className="py-5 text-center space-y-2">
                    <p className="text-xs uppercase tracking-wide text-emerald-800">Your delivery code</p>
                    <p className="font-mono text-4xl font-bold tracking-[0.35em] text-emerald-700">{live.delivery_code}</p>
                    <p className="text-xs text-emerald-900/80 flex items-start gap-1.5 justify-center">
                        <ShieldCheck className="w-3.5 h-3.5 mt-px shrink-0" /> {live.code_instructions}
                    </p>
                </CardContent></Card>
            )}
        </>,
    );
}

