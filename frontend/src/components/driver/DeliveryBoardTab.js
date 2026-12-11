import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { JobNegotiation } from '@/components/driver/JobNegotiation';
import { Countdown } from '@/components/Countdown';
import { UpfrontSlider } from '@/components/UpfrontSlider';
import { NIGERIAN_STATES } from '@/lib/nigeria';
import { apiError } from '@/lib/apiError';
import { toast } from 'sonner';
import { MapPin, ArrowRight, Calendar, Sparkles, Truck, Send, Loader2, Package, Star, Lock } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const naira = (n) => `₦${Math.round(Number(n) || 0).toLocaleString()}`;

/** One posted ("Later") delivery: only what a driver needs to price it — no street address or contacts. */
function BoardCard({ d, canOffer, onChanged }) {
    const [price, setPrice] = useState(String(Math.round(d.budget || 0)));
    const [busy, setBusy] = useState(false);
    const [upfront, setUpfront] = useState(0);

    const sendOffer = async () => {
        const p = Number(price);
        if (!p || p < 500) return toast.error('Minimum offer is ₦500');
        setBusy(true);
        try {
            await axios.post(`${API}/driver/board/${d.id}/offer`, { price: p, upfront_percent: upfront });
            toast.success(`Offer of ${naira(p)}${upfront ? ` (${upfront}% upfront)` : ''} sent — the sender can accept, counter or decline`);
            onChanged?.();
        } catch (err) {
            toast.error(apiError(err, 'Could not send your offer'));
        } finally {
            setBusy(false);
        }
    };

    return (
        <Card className="rounded-sm" data-testid="board-card">
            <CardContent className="p-4 space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex gap-1.5 flex-wrap items-center">
                        {d.recommended && <Badge className="bg-emerald-100 text-emerald-800 hover:bg-emerald-100 text-[11px]" title={d.recommended_reason}><Sparkles className="w-3 h-3 mr-1" />For you</Badge>}
                        {d.from_saved_customer && <Badge className="bg-amber-100 text-amber-800 hover:bg-amber-100 text-[11px]"><Star className="w-3 h-3 mr-1" />Your customer</Badge>}
                        <Countdown to={d.closes_at} />
                    </div>
                    <span className="text-xs text-muted-foreground">{d.offers_count}/{d.max_offers} offers</span>
                </div>

                <div className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1 text-sm">
                    <MapPin className="w-4 h-4 text-blue-600 mt-0.5" />
                    <div>
                        <span className="font-medium">{d.pickup_area}</span>
                        {d.pickup_landmark && <span className="block text-xs text-muted-foreground">Landmark: {d.pickup_landmark}</span>}
                    </div>
                    <MapPin className="w-4 h-4 text-emerald-600 mt-0.5" />
                    <div>
                        <span className="font-medium">{d.delivery_area}</span>
                        {d.delivery_landmark && <span className="block text-xs text-muted-foreground">Landmark: {d.delivery_landmark}</span>}
                    </div>
                </div>
                <p className="text-[11px] text-muted-foreground -mt-1">Full addresses and contacts appear once you get the job.</p>

                <div className="flex flex-wrap gap-1.5">
                    {(d.items || []).map((it, i) => (
                        <span key={i} className="text-xs bg-muted rounded px-2 py-1 inline-flex items-center gap-1.5">
                            {it.image_url && <a href={it.image_url} target="_blank" rel="noreferrer"><img src={it.image_url} alt={it.name} className="w-6 h-6 rounded-sm object-cover" loading="lazy" /></a>}
                            <span className="font-medium">{it.quantity} {it.unit}</span> {it.name}{it.requires_refrigeration ? ' · cold' : ''}
                        </span>
                    ))}
                </div>

                <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                    <span className="inline-flex items-center gap-1 text-foreground font-medium">
                        <Calendar className="w-3.5 h-3.5 text-primary" />
                        {d.preferred_date}{d.date_window_end ? ` – ${d.date_window_end}` : ''}
                    </span>
                    {d.vehicle_types?.length > 0 && <span className="inline-flex items-center gap-1 capitalize"><Truck className="w-3.5 h-3.5" />{d.vehicle_types.join(' / ')}</span>}
                    {d.payment_method && <span>{d.payment_method === 'cash' ? 'Paid in cash' : 'Paid by transfer'}</span>}
                </div>
                {d.notes && <p className="text-xs text-muted-foreground italic">“{d.notes}”</p>}

                <div className="flex items-center justify-between py-2 border-t border-b">
                    <span className="text-xs text-muted-foreground">Sender's budget</span>
                    <span className="font-heading font-bold text-emerald-700">{naira(d.budget)}</span>
                </div>

                {d.my_offer ? (
                    d.negotiation ? (
                        <div className="space-y-1.5">
                            {d.negotiation.expires_at && <Countdown to={d.negotiation.expires_at} label="Offer open for" expiredLabel="Offer expired" testId="offer-countdown" />}
                            <JobNegotiation
                                job={{ id: d.id, delivery_fee: d.budget, total_price: d.budget, can_negotiate: true, negotiation: d.negotiation }}
                                onChanged={onChanged}
                            />
                        </div>
                    ) : (
                        <p className="text-xs text-emerald-700">Offer sent — waiting for the sender.</p>
                    )
                ) : !d.vehicle_match ? (
                    <p className="text-xs text-amber-700 flex items-center gap-1"><Lock className="w-3 h-3" />The sender asked for a different vehicle.</p>
                ) : !canOffer ? (
                    <p className="text-xs text-amber-700 flex items-center gap-1"><Lock className="w-3 h-3" />Finish verification and vehicle setup to send offers.</p>
                ) : (
                    <div className="space-y-2">
                    <UpfrontSlider value={upfront} onChange={setUpfront} price={Number(price)} testId="board-upfront" />
                    <div className="flex gap-2">
                        <div className="relative flex-1">
                            <span className="absolute left-2.5 top-2 text-xs text-muted-foreground">₦</span>
                            <Input type="number" min="500" step="100" value={price} onChange={(e) => setPrice(e.target.value)}
                                className="h-9 pl-6 rounded-sm" data-testid="board-price" />
                        </div>
                        <Button size="sm" className="h-9 rounded-sm" onClick={sendOffer} disabled={busy} data-testid="board-offer-btn">
                            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Send className="w-3.5 h-3.5 mr-1.5" />Send offer</>}
                        </Button>
                    </div>
                    </div>
                )}
            </CardContent>
        </Card>
    );
}

export function DeliveryBoardTab({ onChanged }) {
    const [data, setData] = useState(null);
    const [filters, setFilters] = useState({ pickup_city: '', pickup_state: '', delivery_state: '', vehicle_type: '' });

    const load = useCallback(async () => {
        try {
            const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
            const res = await axios.get(`${API}/driver/board`, { params });
            setData(res.data);
        } catch (err) {
            toast.error(apiError(err, 'Could not load Delivery Requests'));
            setData({ recommended: [], all: [] });
        }
    }, [filters]);

    useEffect(() => { load(); }, [load]);

    const refresh = () => { load(); onChanged?.(); };
    const others = (data?.all || []).filter((d) => !d.recommended);
    const stateSelect = (key, placeholder) => (
        <Select value={filters[key] || 'any'} onValueChange={(v) => setFilters((f) => ({ ...f, [key]: v === 'any' ? '' : v }))}>
            <SelectTrigger className="h-9 rounded-sm bg-background"><SelectValue placeholder={placeholder} /></SelectTrigger>
            <SelectContent>
                <SelectItem value="any">{placeholder}</SelectItem>
                {NIGERIAN_STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
            </SelectContent>
        </Select>
    );

    return (
        <div className="space-y-4 mt-4">
            <p className="text-xs text-muted-foreground">
                <span className="font-semibold text-foreground">Delivery Requests</span> — deliveries senders scheduled for later. Send your price before the timer runs out: up to 5 drivers can offer, and you and the sender can each counter twice.
            </p>
            <div className="grid grid-cols-2 gap-2">
                <Input placeholder="Pickup city" value={filters.pickup_city} className="h-9 rounded-sm bg-background"
                    onChange={(e) => setFilters((f) => ({ ...f, pickup_city: e.target.value }))} />
                <Input placeholder="Vehicle (e.g. van)" value={filters.vehicle_type} className="h-9 rounded-sm bg-background"
                    onChange={(e) => setFilters((f) => ({ ...f, vehicle_type: e.target.value.toLowerCase() }))} />
                {stateSelect('pickup_state', 'Any pickup state')}
                {stateSelect('delivery_state', 'Any drop-off state')}
            </div>

            {!data ? (
                <div className="flex justify-center py-10"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
            ) : (
                <>
                    {data.recommended.length > 0 && (
                        <div className="space-y-2.5">
                            <div className="text-xs font-semibold uppercase tracking-wide text-emerald-700 flex items-center gap-1.5">
                                <Sparkles className="w-3.5 h-3.5" /> Recommended — you're in the pickup or destination city{data.driver_city ? ` (${data.driver_city})` : ''}
                            </div>
                            {data.recommended.map((d) => <BoardCard key={d.id} d={d} canOffer={data.can_offer} onChanged={refresh} />)}
                        </div>
                    )}
                    <div className="space-y-2.5">
                        <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                            {data.recommended.length ? 'Other delivery requests' : 'All delivery requests'}
                        </div>
                        {others.length === 0 && data.recommended.length === 0 ? (
                            <Card className="rounded-sm"><CardContent className="py-10 text-center space-y-1">
                                <Package className="w-10 h-10 mx-auto text-muted-foreground/50" />
                                <p className="text-sm font-medium">No delivery requests right now</p>
                                <p className="text-xs text-muted-foreground">Try other filters or check back later.</p>
                            </CardContent></Card>
                        ) : others.map((d) => <BoardCard key={d.id} d={d} canOffer={data.can_offer} onChanged={refresh} />)}
                    </div>
                </>
            )}
        </div>
    );
}

export default DeliveryBoardTab;
