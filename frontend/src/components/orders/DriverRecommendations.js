import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { motion, AnimatePresence } from 'framer-motion';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
    Star,
    MapPin,
    Clock,
    Truck,
    X,
    Loader2,
    RefreshCw,
    CheckCircle2,
    Phone,
    Radar,
    ArrowRight,
    UserX,
} from 'lucide-react';
import { toast } from 'sonner';
import { Switch } from '@/components/ui/switch';
import { MerchantNegotiationBubble } from '@/components/orders/NegotiationBubble';
import { Countdown } from '@/components/Countdown';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TIER_STYLES = {
    newbie: 'bg-slate-100 text-slate-600',
    bronze: 'bg-orange-100 text-orange-700',
    silver: 'bg-zinc-200 text-zinc-700',
    gold: 'bg-amber-100 text-amber-700',
    platinum: 'bg-cyan-100 text-cyan-700',
    emerald: 'bg-emerald-100 text-emerald-700',
    diamond: 'bg-indigo-100 text-indigo-700',
};

const RANK_STYLES = [
    'from-amber-400 to-yellow-500 text-white',
    'from-slate-400 to-slate-500 text-white',
    'from-orange-400 to-amber-600 text-white',
];

const OFFER_STATUS_LABEL = {
    rejected: 'Declined',
    removed: 'Removed by you',
    superseded: 'Offer closed',
    expired: 'Went offline',
};

const initials = (name = '') =>
    name.split(' ').filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join('') || '?';

// Preview matches and live offers have different shapes — normalise both.
const normalise = (rec) => {
    const d = rec.driver || rec;
    return {
        key: rec.offer_id || rec.driver_id || d.id,
        offerId: rec.offer_id,
        driverId: rec.driver_id || d.id,
        name: d.full_name || 'Driver',
        rating: d.rating || 0,
        totalRatings: d.total_ratings || 0,
        tier: d.trust_tier || 'newbie',
        trips: d.total_trips || 0,
        phone: d.phone,
        distance: rec.distance_km,
        eta: rec.eta_minutes,
        score: rec.score,
        vehicle: rec.vehicle || {},
        status: rec.status,
    };
};

export function DriverRecommendationCard({ rec, rank, onRemove, removing, removeLabel = 'Not this driver', statusNote, children }) {
    const r = normalise(rec);
    const vehicle = [r.vehicle.color, r.vehicle.make, r.vehicle.model].filter(Boolean).join(' ');
    const matchPct = r.score != null ? Math.round(Math.min(1, r.score) * 100) : null;

    return (
        <motion.div
            layout
            initial={{ opacity: 0, y: 12, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, x: -40, scale: 0.96 }}
            transition={{ type: 'spring', stiffness: 380, damping: 32 }}
        >
            <Card className="rounded-sm border hover:border-primary/40 hover:shadow-md transition-all" data-testid={`driver-rec-${rank}`}>
                <CardContent className="p-4">
                    <div className="flex items-start gap-3">
                        <div className="relative shrink-0">
                            <div className="w-12 h-12 rounded-full bg-gradient-to-br from-primary/15 to-primary/5 flex items-center justify-center font-semibold text-primary">
                                {initials(r.name)}
                            </div>
                            <span className={`absolute -bottom-1 -right-1 w-6 h-6 rounded-full bg-gradient-to-br ${RANK_STYLES[rank - 1] || 'from-slate-300 to-slate-400 text-white'} text-[11px] font-bold flex items-center justify-center ring-2 ring-white`}>
                                {rank}
                            </span>
                        </div>

                        <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2 flex-wrap">
                                <span className="font-semibold truncate">{r.name}</span>
                                <Badge className={`text-[10px] capitalize ${TIER_STYLES[r.tier] || TIER_STYLES.newbie}`}>{r.tier}</Badge>
                            </div>
                            <div className="flex items-center gap-3 text-sm text-muted-foreground mt-0.5 flex-wrap">
                                <span className="inline-flex items-center gap-1">
                                    <Star className="w-3.5 h-3.5 fill-yellow-400 text-yellow-400" />
                                    {r.rating ? r.rating.toFixed(1) : 'New'}
                                    {r.totalRatings > 0 && <span className="text-xs">({r.totalRatings})</span>}
                                </span>
                                <span>{r.trips} trips</span>
                            </div>
                            {(vehicle || r.vehicle.type) && (
                                <div className="flex items-center gap-1.5 text-xs text-muted-foreground mt-1.5">
                                    <Truck className="w-3.5 h-3.5" />
                                    <span className="capitalize">{vehicle || r.vehicle.type}</span>
                                    {r.vehicle.plate && <code className="bg-muted px-1.5 rounded">{r.vehicle.plate}</code>}
                                    {['electric', 'cng', 'hybrid'].includes(r.vehicle.fuel_type) && (
                                        <span className="text-[10px] uppercase tracking-wide rounded px-1.5 py-0.5 bg-emerald-50 text-emerald-700 border border-emerald-200">
                                            {r.vehicle.fuel_type === 'cng' ? 'CNG' : r.vehicle.fuel_type}
                                        </span>
                                    )}
                                </div>
                            )}
                        </div>

                        <div className="text-right shrink-0">
                            {r.distance != null && (
                                <div className="flex items-center justify-end gap-1 font-semibold">
                                    <MapPin className="w-3.5 h-3.5 text-primary" />
                                    {r.distance} km
                                </div>
                            )}
                            {r.eta != null && (
                                <div className="flex items-center justify-end gap-1 text-xs text-muted-foreground mt-0.5">
                                    <Clock className="w-3 h-3" />~{r.eta} min away
                                </div>
                            )}
                        </div>
                    </div>

                    {matchPct != null && (
                        <div className="mt-3 flex items-center gap-2">
                            <div className="flex-1 h-1.5 rounded-full bg-muted overflow-hidden">
                                <motion.div
                                    className="h-full rounded-full bg-gradient-to-r from-primary/70 to-primary"
                                    initial={{ width: 0 }}
                                    animate={{ width: `${matchPct}%` }}
                                    transition={{ duration: 0.6, ease: 'easeOut' }}
                                />
                            </div>
                            <span className="text-xs text-muted-foreground w-16 text-right">{matchPct}% match</span>
                        </div>
                    )}

                    {children}

                    {(onRemove || statusNote) && (
                        <div className="mt-3 pt-3 border-t flex items-center justify-between gap-2">
                            <span className="text-xs text-muted-foreground flex items-center gap-1.5">
                                {statusNote}
                            </span>
                            {onRemove && (
                                <Button
                                    variant="ghost"
                                    size="sm"
                                    className="text-red-600 hover:text-red-700 hover:bg-red-50 h-8"
                                    onClick={() => onRemove(r)}
                                    disabled={removing}
                                    data-testid={`remove-driver-${rank}`}
                                >
                                    {removing ? <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <X className="w-3.5 h-3.5 mr-1.5" />}
                                    {removeLabel}
                                </Button>
                            )}
                        </div>
                    )}
                </CardContent>
            </Card>
        </motion.div>
    );
}

export function EmptyDriverSlot({ city, onSearchAgain, searching, partnerName }) {
    return (
        <motion.div layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="rounded-sm border-2 border-dashed border-muted-foreground/20 p-4 flex items-center justify-between gap-3 text-sm text-muted-foreground">
                <span className="flex items-center gap-2">
                    <Radar className="w-4 h-4 animate-pulse" />
                    No other available {partnerName ? `${partnerName} ` : ''}drivers in {city || 'this city'} right now
                </span>
                {onSearchAgain && (
                    <Button variant="outline" size="sm" className="rounded-sm h-8" onClick={onSearchAgain} disabled={searching}>
                        {searching ? <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5 mr-1.5" />}
                        Search again
                    </Button>
                )}
            </div>
        </motion.div>
    );
}

/**
 * Pre-order: the top 3 drivers in the pickup city. Removing one pulls in the next best.
 */
export function DriverRecommendationList({ matches, target = 3, city, onRemove, removingId, onSearchAgain, searching }) {
    const empty = Math.max(0, target - matches.length);
    return (
        <div className="space-y-3">
            <AnimatePresence mode="popLayout" initial={false}>
                {matches.map((m, i) => (
                    <DriverRecommendationCard
                        key={m.driver_id}
                        rec={m}
                        rank={i + 1}
                        onRemove={onRemove}
                        removing={removingId === m.driver_id}
                        statusNote={<><CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Available now</>}
                    />
                ))}
                {matches.length > 0 && Array.from({ length: empty }).map((_, i) => (
                    <EmptyDriverSlot key={`empty-${i}`} city={city} onSearchAgain={i === 0 ? onSearchAgain : undefined} searching={searching} />
                ))}
            </AnimatePresence>
        </div>
    );
}

/**
 * Post-order: live offers. All 3 drivers are offered at once; first to accept wins.
 * Declines/removals are refilled server-side with the next-best driver in the city.
 */
export function DriverOffersPanel({ orderId }) {
    const [data, setData] = useState(null);
    const [removingId, setRemovingId] = useState(null);
    const [refilling, setRefilling] = useState(false);
    const [togglingAuto, setTogglingAuto] = useState(false);
    const acceptedNotified = useRef(false);

    const load = useCallback(async () => {
        try {
            const response = await axios.get(`${API}/orders/${orderId}/offers`);
            setData(response.data);
        } catch (error) {
            console.error('Failed to load driver offers:', error);
        }
    }, [orderId]);

    const refill = useCallback(async (silent = false) => {
        if (!silent) setRefilling(true);
        try {
            const response = await axios.post(`${API}/orders/${orderId}/offers/refill`);
            setData(response.data);
            if (!silent) {
                const n = response.data.replacements_offered || 0;
                n > 0 ? toast.success(`Offered to ${n} more driver${n > 1 ? 's' : ''}`) : toast.info('No new drivers available yet');
            }
        } catch (error) {
            if (!silent) toast.error(error.response?.data?.detail || 'Search failed');
        } finally {
            if (!silent) setRefilling(false);
        }
    }, [orderId]);

    const accepted = data?.accepted;
    const underTarget = data && !accepted && data.active_count < data.target;
    const autoSearch = !!data?.auto_dispatch;
    const partnerName = data?.partner?.name;

    // Poll for accept / decline updates until a driver accepts
    useEffect(() => {
        load();
        if (accepted) return undefined;
        const t = setInterval(load, 5000);
        return () => clearInterval(t);
    }, [load, accepted]);

    // Quietly keep looking while there are empty slots — only when auto-search is on
    useEffect(() => {
        if (!underTarget || !autoSearch) return undefined;
        const t = setInterval(() => refill(true), 20000);
        return () => clearInterval(t);
    }, [underTarget, autoSearch, refill]);

    const toggleAutoSearch = async (enabled) => {
        setTogglingAuto(true);
        try {
            const response = await axios.put(`${API}/orders/${orderId}/auto-dispatch`, { enabled });
            setData(response.data);
            toast.success(enabled ? 'Auto-search on — we’ll keep finding drivers for you' : 'Auto-search off — you pick when to search');
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Could not update auto-search');
        } finally {
            setTogglingAuto(false);
        }
    };

    useEffect(() => {
        if (accepted && !acceptedNotified.current) {
            acceptedNotified.current = true;
            toast.success(`${accepted.driver.full_name} accepted your delivery!`);
        }
    }, [accepted]);

    const removeOffer = async (rec) => {
        setRemovingId(rec.offerId);
        try {
            const response = await axios.post(`${API}/orders/${orderId}/offers/${rec.offerId}/remove`);
            setData(response.data);
            const n = response.data.replacements_offered || 0;
            toast.success(n > 0 ? `${rec.name} removed. Next best driver notified.` : `${rec.name} removed.`);
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Could not remove driver');
            load();
        } finally {
            setRemovingId(null);
        }
    };

    if (!data) {
        return (
            <div className="py-16 flex justify-center">
                <Loader2 className="w-6 h-6 animate-spin text-primary" />
            </div>
        );
    }

    if (accepted) {
        const r = normalise(accepted);
        return (
            <div className="space-y-4">
                <Card className="rounded-sm border-emerald-200 bg-gradient-to-br from-emerald-50 via-white to-teal-50">
                    <CardContent className="p-6 text-center space-y-3">
                        <div className="w-14 h-14 mx-auto rounded-full bg-emerald-100 flex items-center justify-center">
                            <CheckCircle2 className="w-7 h-7 text-emerald-600" />
                        </div>
                        <h3 className="font-heading font-bold text-xl">{r.name} is on the way</h3>
                        <p className="text-sm text-muted-foreground">Order {data.tracking_code} has been accepted.</p>
                    </CardContent>
                </Card>
                <DriverRecommendationCard
                    rec={accepted}
                    rank={1}
                    statusNote={r.phone ? (
                        <a href={`tel:${r.phone}`} className="inline-flex items-center gap-1.5 text-primary font-medium">
                            <Phone className="w-3.5 h-3.5" /> {r.phone}
                        </a>
                    ) : null}
                />
                <Link to={`/track/${data.tracking_code}`} className="block">
                    <Button className="w-full h-12 rounded-sm">
                        Track delivery <ArrowRight className="w-4 h-4 ml-2" />
                    </Button>
                </Link>
            </div>
        );
    }

    const empty = Math.max(0, data.target - data.active.length);

    return (
        <div className="space-y-4">
            <Card className="rounded-sm border-primary/20 bg-gradient-to-br from-primary/5 via-white to-white">
                <CardContent className="p-5 flex items-center gap-4">
                    <div className="relative w-12 h-12 shrink-0">
                        <span className="absolute inset-0 rounded-full bg-primary/20 animate-ping" />
                        <span className="relative w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center">
                            <Radar className="w-6 h-6 text-primary" />
                        </span>
                    </div>
                    <div className="min-w-0 flex-1">
                        <div className="font-semibold flex items-center gap-2 flex-wrap">
                            {data.is_instant === false ? 'Posted to Delivery Requests' : 'Waiting for a driver to accept'}
                            {data.is_instant === false && <Countdown to={data.closes_at} />}
                        </div>
                        <div className="text-sm text-muted-foreground">
                            {data.is_instant === false ? (
                                <>
                                    {data.active_count} of {data.target} driver offers
                                    {data.preferred_date ? ` · ${data.preferred_date}${data.date_window_end ? ` – ${data.date_window_end}` : ''}` : ''}
                                    {' · accept, counter (2 each) or decline'}
                                </>
                            ) : (
                                <>
                                    Offered to {data.active_count} of {data.target} top {partnerName ? `${partnerName} ` : ''}drivers in {data.city || 'your city'} · first to accept gets the job
                                    {data.partner && !data.partner.allow_driver_negotiation && ' · fixed rate'}
                                </>
                            )}
                        </div>
                    </div>
                    {data.is_instant !== false && (
                        <label className="flex flex-col items-center gap-1 shrink-0 cursor-pointer" title="Keep offering to new drivers automatically">
                            <Switch checked={autoSearch} onCheckedChange={toggleAutoSearch} disabled={togglingAuto} data-testid="auto-search-switch" />
                            <span className="text-[11px] text-muted-foreground">Auto-search</span>
                        </label>
                    )}
                </CardContent>
            </Card>

            <div className="space-y-3">
                <AnimatePresence mode="popLayout" initial={false}>
                    {data.active.map((offer, i) => (
                        <DriverRecommendationCard
                            key={offer.offer_id}
                            rec={offer}
                            rank={i + 1}
                            onRemove={removeOffer}
                            removing={removingId === offer.offer_id}
                            removeLabel="Remove"
                            statusNote={offer.negotiation
                                ? <>Negotiating price</>
                                : <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Awaiting response</>}
                        >
                            <MerchantNegotiationBubble
                                orderId={orderId}
                                negotiation={offer.negotiation}
                                offeredPrice={data.delivery_fee}
                                driverName={offer.driver?.full_name}
                                onChanged={load}
                            />
                        </DriverRecommendationCard>
                    ))}
                    {data.is_instant === false && data.active.length === 0 && (
                        <div key="board-wait" className="rounded-sm border-2 border-dashed border-muted-foreground/20 p-4 text-sm text-muted-foreground flex items-center gap-2">
                            <Radar className="w-4 h-4 animate-pulse" /> Drivers in the pickup and destination cities see this in Delivery Requests — their offers (name, rating, price) appear here.
                        </div>
                    )}
                    {data.is_instant !== false && Array.from({ length: Math.min(empty, 1) }).map((_, i) => (
                        <EmptyDriverSlot
                            key={`empty-${i}`}
                            city={data.city}
                            partnerName={partnerName}
                            onSearchAgain={i === 0 ? () => refill(false) : undefined}
                            searching={refilling}
                        />
                    ))}
                </AnimatePresence>
            </div>

            {data.history.length > 0 && (
                <div className="rounded-sm border bg-muted/30 p-3">
                    <div className="text-xs font-medium text-muted-foreground mb-2 uppercase tracking-wide">Earlier offers</div>
                    <div className="space-y-1.5">
                        {data.history.map((h) => (
                            <div key={h.offer_id} className="flex items-center justify-between text-sm">
                                <span className="flex items-center gap-2 text-muted-foreground">
                                    <UserX className="w-3.5 h-3.5" />
                                    {h.driver.full_name}
                                </span>
                                <span className="text-xs text-muted-foreground">{h.status === 'expired' && h.reason === 'timeout' ? 'No response' : (OFFER_STATUS_LABEL[h.status] || h.status)}</span>
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </div>
    );
}

export default DriverOffersPanel;
