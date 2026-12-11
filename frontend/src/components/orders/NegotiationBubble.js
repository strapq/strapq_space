import { useState } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { motion } from 'framer-motion';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { MessageSquareMore, Loader2, Check, X, Hourglass } from 'lucide-react';
import { UpfrontBadge } from '@/components/UpfrontSlider';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const naira = (n) => `₦${Math.round(Number(n) || 0).toLocaleString()}`;
const errText = (e, fallback) => {
    const d = e?.response?.data?.detail;
    return (typeof d === 'string' ? d : d?.message) || fallback;
};

/**
 * Merchant view of one driver's price ask on a live offer:
 * accept the ask (driver gets the job), counter once more, or decline (next driver is offered).
 */
export function MerchantNegotiationBubble({ orderId, negotiation: neg, offeredPrice, driverName, onChanged }) {
    const [countering, setCountering] = useState(false);
    const [price, setPrice] = useState('');
    const [busy, setBusy] = useState(null);
    if (!neg) return null;

    const run = async (key, fn, success) => {
        setBusy(key);
        try {
            const res = await fn();
            if (success) toast.success(success);
            setCountering(false);
            setPrice('');
            onChanged?.(res?.data);
        } catch (e) {
            toast.error(errText(e, 'Something went wrong'));
            onChanged?.();
        } finally {
            setBusy(null);
        }
    };

    const first = driverName?.split(' ')[0] || 'Driver';
    const ask = neg.driver_price ?? neg.latest_price;
    const diff = offeredPrice ? Math.round(ask - offeredPrice) : 0;
    // Sensible middle ground between our price and their ask
    const middle = offeredPrice ? Math.round(((Number(offeredPrice) + Number(ask)) / 2) / 50) * 50 : null;

    const accept = () => run('accept', () => axios.post(`${API}/orders/${orderId}/negotiate/${neg.id}/accept`),
        `Deal at ${naira(neg.latest_price)} — ${first} is assigned`);
    const decline = () => run('decline', () => axios.post(`${API}/orders/${orderId}/negotiate/${neg.id}/decline`),
        `Declined ${first}'s price — next driver notified`);
    const counter = (value) => {
        const p = Number(value);
        if (!p || p < 500) return toast.error('Minimum is ₦500');
        run('counter', () => axios.post(`${API}/orders/${orderId}/negotiate`, { price: p, negotiation_id: neg.id }),
            `Countered with ${naira(p)}`);
    };

    if (!neg.your_turn) {
        return (
            <div className="mt-3 rounded-md bg-violet-50 border border-violet-100 px-3 py-2 text-sm flex items-center gap-2" data-testid="merchant-neg-waiting">
                <Hourglass className="w-4 h-4 text-violet-600 animate-pulse" />
                You offered <b>{naira(neg.latest_price)}</b> · waiting for {first}
                <UpfrontBadge percent={neg.upfront_percent} price={neg.latest_price} />
            </div>
        );
    }

    return (
        <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            className="mt-3 rounded-md border border-violet-200 bg-gradient-to-r from-violet-50 to-fuchsia-50 px-3 py-2.5"
            data-testid="merchant-neg-bubble"
        >
            <div className="flex items-center gap-2 text-sm mb-2">
                <MessageSquareMore className="w-4 h-4 text-violet-600" />
                <span>
                    {first} asks <b className="text-violet-700 text-base">{naira(ask)}</b>
                    {diff > 0 && <span className="text-xs text-muted-foreground"> (+{naira(diff)} on your {naira(offeredPrice)})</span>}
                </span>
                <UpfrontBadge percent={neg.upfront_percent} price={neg.latest_price} />
            </div>
            {neg.upfront_percent > 0 && (
                <p className="text-[11px] text-amber-800 mb-2" data-testid="merchant-neg-upfront-note">
                    Accepting means you pay {neg.upfront_percent}% ({naira(neg.latest_price * neg.upfront_percent / 100)}) to the driver before pickup; the rest on delivery.
                </p>
            )}
            <div className="flex flex-wrap gap-2">
                <Button size="sm" className="h-8 rounded-sm bg-green-600 hover:bg-green-700" onClick={accept} disabled={!!busy} data-testid="merchant-neg-accept">
                    {busy === 'accept' ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Check className="w-4 h-4 mr-1" />Accept {naira(ask)}</>}
                </Button>
                {neg.can_counter && (
                    <Button size="sm" variant="outline" className="h-8 rounded-sm border-violet-200 text-violet-700"
                        onClick={() => setCountering((c) => !c)} disabled={!!busy} data-testid="merchant-neg-counter">
                        Counter · {neg.rounds_left} left
                    </Button>
                )}
                <Button size="sm" variant="ghost" className="h-8 rounded-sm text-muted-foreground hover:text-red-600" onClick={decline} disabled={!!busy} data-testid="merchant-neg-decline">
                    <X className="w-4 h-4 mr-1" />Decline
                </Button>
            </div>
            {countering && (
                <div className="mt-2 flex flex-wrap gap-2 items-center">
                    {middle && middle > Number(offeredPrice) && middle < Number(ask) && (
                        <button type="button" onClick={() => counter(middle)} disabled={!!busy}
                            className="px-3 py-1.5 rounded-full text-xs font-semibold bg-white border border-violet-200 text-violet-700 hover:bg-violet-600 hover:text-white transition-all"
                            data-testid="merchant-neg-middle">
                            Meet halfway · {naira(middle)}
                        </button>
                    )}
                    <Input type="number" inputMode="numeric" placeholder="Your price" value={price}
                        onChange={(e) => setPrice(e.target.value)} className="h-8 w-32 rounded-sm bg-white" data-testid="merchant-neg-input" />
                    <Button size="sm" className="h-8 rounded-sm bg-violet-600 hover:bg-violet-700" disabled={!price || !!busy}
                        onClick={() => counter(price)} data-testid="merchant-neg-send">
                        {busy === 'counter' ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Send'}
                    </Button>
                </div>
            )}
        </motion.div>
    );
}

export default MerchantNegotiationBubble;
