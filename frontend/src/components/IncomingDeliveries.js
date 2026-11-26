import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Link } from 'react-router-dom';
import { PackageOpen, Eye, EyeOff, Loader2, Truck, ShieldCheck, ArrowRight } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_LABEL = {
    pending: 'Finding a driver',
    dispatched: 'Finding a driver',
    matched: 'Driver assigned',
    in_transit: 'On the way',
};

/**
 * "A delivery is coming your way" — shown to recipients matched by email/phone.
 * The 6-digit code is fetched on demand and never shown to the driver.
 */
export function IncomingDeliveries() {
    const [items, setItems] = useState([]);
    const [codes, setCodes] = useState({});      // order_id → { code, status, loading }

    const load = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/deliveries/incoming`);
            setItems(res.data.deliveries || []);
        } catch {
            // non-critical
        }
    }, []);

    useEffect(() => {
        load();
        const t = setInterval(() => { if (!document.hidden) load(); }, 30000);
        return () => clearInterval(t);
    }, [load]);

    const toggleCode = async (orderId) => {
        if (codes[orderId]?.code) {
            setCodes((c) => ({ ...c, [orderId]: undefined }));
            return;
        }
        setCodes((c) => ({ ...c, [orderId]: { loading: true } }));
        try {
            const res = await axios.get(`${API}/orders/${orderId}/delivery-code`);
            setCodes((c) => ({ ...c, [orderId]: { code: res.data.code, status: res.data.status, detail: res.data.detail } }));
        } catch (e) {
            setCodes((c) => ({ ...c, [orderId]: { status: 'error', detail: e.response?.data?.detail || 'Could not load code' } }));
        }
    };

    if (items.length === 0) return null;

    return (
        <section className="space-y-3" data-testid="incoming-deliveries">
            {items.map((d) => {
                const c = codes[d.order_id];
                return (
                    <div key={d.order_id}
                        className="relative overflow-hidden rounded-xl border border-emerald-200 bg-gradient-to-br from-emerald-50 via-white to-sky-50 p-4 sm:p-5 shadow-sm">
                        <div className="absolute -right-6 -top-6 w-24 h-24 rounded-full bg-emerald-200/40 blur-2xl pointer-events-none" />
                        <div className="flex flex-col sm:flex-row sm:items-center gap-4">
                            <div className="flex items-start gap-3 flex-1 min-w-0">
                                <div className="w-11 h-11 rounded-full bg-emerald-600 text-white flex items-center justify-center shrink-0 shadow">
                                    <PackageOpen className="w-5 h-5" />
                                </div>
                                <div className="min-w-0">
                                    <p className="font-semibold">
                                        {d.sender_name || 'Someone'} is sending you a package
                                    </p>
                                    <p className="text-xs text-muted-foreground flex flex-wrap items-center gap-x-2 gap-y-1 mt-0.5">
                                        <span className="font-mono">{d.tracking_code}</span>
                                        {d.pickup_city && d.delivery_city && (
                                            <span className="flex items-center gap-1">{d.pickup_city} <ArrowRight className="w-3 h-3" /> {d.delivery_city}</span>
                                        )}
                                        <Badge variant="secondary" className="text-[10px]">{STATUS_LABEL[d.status] || d.status}</Badge>
                                        {d.driver_name && <span className="flex items-center gap-1"><Truck className="w-3 h-3" />{d.driver_name}</span>}
                                        {d.code_ready && (
                                            <Link to={`/track/${d.tracking_code}`} className="text-primary font-medium hover:underline" data-testid="incoming-track-link">
                                                Track & chat
                                            </Link>
                                        )}
                                    </p>
                                </div>
                            </div>

                            {d.code_ready ? (
                                <div className="flex items-center gap-3 sm:justify-end">
                                    {c?.code && (
                                        <span className="font-mono text-2xl sm:text-3xl font-bold tracking-[0.3em] text-emerald-700 animate-in fade-in zoom-in"
                                            data-testid="incoming-delivery-code">
                                            {c.code}
                                        </span>
                                    )}
                                    <Button size="sm" variant={c?.code ? 'outline' : 'default'}
                                        className={c?.code ? '' : 'bg-emerald-600 hover:bg-emerald-700'}
                                        onClick={() => toggleCode(d.order_id)} disabled={c?.loading}
                                        data-testid="show-delivery-code">
                                        {c?.loading ? <Loader2 className="w-4 h-4 animate-spin" />
                                            : c?.code ? <><EyeOff className="w-4 h-4 mr-1" /> Hide</>
                                            : <><Eye className="w-4 h-4 mr-1" /> Show my code</>}
                                    </Button>
                                </div>
                            ) : (
                                <p className="text-xs text-muted-foreground sm:text-right">Your code appears once a driver is assigned</p>
                            )}
                        </div>

                        {(c?.code || (c && !c.loading && !c.code)) && (
                            <p className="mt-3 text-xs flex items-start gap-1.5 text-emerald-900/80">
                                <ShieldCheck className="w-3.5 h-3.5 shrink-0 mt-px text-emerald-600" />
                                {c?.code
                                    ? 'Give this code to the driver only after you have physically received your items.'
                                    : (c.detail || (c.status === 'locked' ? 'Too many wrong tries. Ask the sender to reissue your code.' : `Code ${c.status}. Ask the sender to reissue it.`))}
                            </p>
                        )}
                    </div>
                );
            })}
        </section>
    );
}
