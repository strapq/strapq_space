import { useState } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { MessageSquareMore, Loader2, Check, X, Lock, Hourglass } from 'lucide-react';
import { UpfrontSlider, UpfrontBadge } from '@/components/UpfrontSlider';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const MIN_PRICE = 500;
const naira = (n) => `₦${Math.round(Number(n) || 0).toLocaleString()}`;
const errText = (e, fallback) => {
    const d = e?.response?.data?.detail;
    return (typeof d === 'string' ? d : d?.message) || fallback;
};

/**
 * Driver-side price negotiation for a pending job offer.
 * Driver can counter (capped by the carrier's policy), then accept / counter / decline the merchant's reply.
 */
export function JobNegotiation({ job, onChanged }) {
    const base = Number(job.delivery_fee || job.total_price || 0);
    const cap = job.max_price != null ? Number(job.max_price) : null;
    const neg = job.negotiation;
    const [open, setOpen] = useState(false);
    const [custom, setCustom] = useState('');
    const [busy, setBusy] = useState(null);
    const [upfront, setUpfront] = useState(neg?.upfront_percent ?? job.upfront_percent ?? 0);

    const clamp = (p) => Math.max(MIN_PRICE, cap != null ? Math.min(p, cap) : p);
    const anchor = neg?.latest_price || base;
    const chips = [10, 20, 30]
        .map((pct) => ({ pct, price: clamp(Math.round((anchor * (1 + pct / 100)) / 50) * 50) }))
        .filter((c, i, arr) => c.price > anchor && arr.findIndex((x) => x.price === c.price) === i);

    const run = async (key, fn, success) => {
        setBusy(key);
        try {
            await fn();
            if (success) toast.success(success);
            setOpen(false);
            setCustom('');
            onChanged?.();
        } catch (e) {
            toast.error(errText(e, 'Something went wrong'));
            onChanged?.();
        } finally {
            setBusy(null);
        }
    };

    const sendCounter = (price) => {
        const p = Number(price);
        if (!p || p < MIN_PRICE) return toast.error(`Minimum is ${naira(MIN_PRICE)}`);
        if (cap != null && p > cap) return toast.error(`Max you can ask is ${naira(cap)}`);
        run('counter', () => axios.post(`${API}/orders/${job.id}/negotiate`, { price: p, upfront_percent: upfront }),
            `Asked ${naira(p)}${upfront ? ` with ${upfront}% upfront` : ''} — waiting for the sender`);
    };
    const accept = () => run('accept', () => axios.post(`${API}/orders/${job.id}/negotiate/${neg.id}/accept`),
        `Deal! ${naira(neg.latest_price)} agreed — job is yours`);
    const decline = () => run('decline', () => axios.post(`${API}/orders/${job.id}/negotiate/${neg.id}/decline`), 'Negotiation closed');

    // Fixed-price jobs: one quiet line explaining why
    if (!job.can_negotiate && !neg) {
        return job.negotiation_note ? (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground mb-3" data-testid="negotiation-locked">
                <Lock className="w-3 h-3" /> {job.negotiation_note}
            </div>
        ) : null;
    }

    const counterPicker = (
        <div className="mt-2 space-y-2 animate-in fade-in slide-in-from-top-1 duration-200" data-testid="counter-picker">
            <div className="flex flex-wrap gap-2">
                {chips.map((c) => (
                    <button
                        key={c.pct}
                        type="button"
                        onClick={() => sendCounter(c.price)}
                        disabled={!!busy}
                        className="px-3 py-1.5 rounded-full text-xs font-semibold bg-white border border-violet-200 text-violet-700 hover:bg-violet-600 hover:text-white hover:scale-105 transition-all"
                        data-testid={`counter-chip-${c.pct}`}
                    >
                        +{c.pct}% · {naira(c.price)}
                    </button>
                ))}
            </div>
            <div className="flex gap-2">
                <Input
                    type="number"
                    inputMode="numeric"
                    placeholder={cap != null ? `Your price (max ${naira(cap)})` : 'Your price'}
                    value={custom}
                    onChange={(e) => setCustom(e.target.value)}
                    className="h-9 rounded-sm bg-white"
                    data-testid="counter-input"
                />
                <Button size="sm" className="h-9 rounded-sm bg-violet-600 hover:bg-violet-700" disabled={!custom || !!busy}
                    onClick={() => sendCounter(custom)} data-testid="counter-send-btn">
                    {busy === 'counter' ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Send'}
                </Button>
            </div>
            <UpfrontSlider value={upfront} onChange={setUpfront} price={Number(custom) || anchor} testId="counter-upfront" />
        </div>
    );

    // No negotiation yet: a single "Counter" entry point
    if (!neg) {
        return (
            <div className="mb-3">
                <button
                    type="button"
                    onClick={() => setOpen((o) => !o)}
                    className="flex items-center gap-1.5 text-sm font-medium text-violet-700 hover:text-violet-900"
                    data-testid="open-counter-btn"
                >
                    <MessageSquareMore className="w-4 h-4" />
                    {open ? 'Keep offered price' : 'Name your price'}
                    {cap != null && <span className="text-xs text-muted-foreground font-normal">· up to {naira(cap)}</span>}
                </button>
                {open && counterPicker}
            </div>
        );
    }

    // Waiting for the merchant
    if (!neg.your_turn) {
        return (
            <div className="mb-3 rounded-md bg-violet-50 border border-violet-100 px-3 py-2 flex items-center justify-between gap-2" data-testid="negotiation-waiting">
                <div className="flex items-center gap-2 text-sm">
                    <Hourglass className="w-4 h-4 text-violet-600 animate-pulse" />
                    <span>You asked <b>{naira(neg.latest_price)}</b> · waiting for the sender</span>
                    <UpfrontBadge percent={neg.upfront_percent} amount={neg.upfront_amount} />
                </div>
                <button type="button" onClick={decline} disabled={!!busy} className="text-xs text-muted-foreground hover:text-red-600" data-testid="negotiation-withdraw-btn">
                    Withdraw
                </button>
            </div>
        );
    }

    // Merchant replied: accept / counter / decline
    return (
        <div className="mb-3 rounded-md bg-gradient-to-r from-violet-50 to-fuchsia-50 border border-violet-200 px-3 py-2.5" data-testid="negotiation-reply">
            <div className="text-sm mb-2">
                Merchant offers <b className="text-violet-700 text-base">{naira(neg.latest_price)}</b>
                {neg.driver_price && <span className="text-xs text-muted-foreground"> (you asked {naira(neg.driver_price)})</span>}
                <UpfrontBadge percent={neg.upfront_percent} price={neg.latest_price} className="ml-2" />
            </div>
            <div className="flex gap-2">
                <Button size="sm" className="h-8 rounded-sm bg-green-600 hover:bg-green-700" onClick={accept} disabled={!!busy} data-testid="negotiation-accept-btn">
                    {busy === 'accept' ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Check className="w-4 h-4 mr-1" />Take it</>}
                </Button>
                {neg.can_counter && (
                    <Button size="sm" variant="outline" className="h-8 rounded-sm border-violet-200 text-violet-700" onClick={() => setOpen((o) => !o)} disabled={!!busy} data-testid="negotiation-counter-btn">
                        Counter · {neg.rounds_left} left
                    </Button>
                )}
                <Button size="sm" variant="ghost" className="h-8 rounded-sm text-muted-foreground hover:text-red-600" onClick={decline} disabled={!!busy} data-testid="negotiation-decline-btn">
                    <X className="w-4 h-4" />
                </Button>
            </div>
            {open && counterPicker}
        </div>
    );
}

/** "Take up to N orders at once" stepper — capped by platform and the driver's company. */
export function OrderCapacityStepper({ prefs, onSaved }) {
    const [saving, setSaving] = useState(false);
    if (!prefs) return null;
    const value = prefs.max_active_orders || 1;
    const max = prefs.allowed_max || 1;

    const save = async (next) => {
        if (next < 1 || next > max || next === value) return;
        setSaving(true);
        try {
            const { data } = await axios.put(`${API}/driver/preferences`, { max_active_orders: next });
            onSaved?.(data);
            toast.success(next === 1 ? 'One order at a time' : `You can now carry ${next} orders at once`);
        } catch (e) {
            toast.error(errText(e, 'Could not update'));
        } finally {
            setSaving(false);
        }
    };

    return (
        <div className="flex items-center justify-between rounded-md border bg-card px-3 py-2" data-testid="capacity-stepper">
            <div className="text-sm">
                <div className="font-medium">Orders at once</div>
                <div className="text-xs text-muted-foreground">
                    {prefs.active_count || 0} active of {prefs.capacity || value}
                    {prefs.company ? ` · ${prefs.company} allows ${max}` : ''}
                </div>
            </div>
            <div className="flex items-center gap-2">
                <Button size="icon" variant="outline" className="h-8 w-8 rounded-full" disabled={saving || value <= 1}
                    onClick={() => save(value - 1)} data-testid="capacity-minus">−</Button>
                <span className="w-5 text-center font-heading font-bold" data-testid="capacity-value">{value}</span>
                <Button size="icon" variant="outline" className="h-8 w-8 rounded-full" disabled={saving || value >= max}
                    onClick={() => save(value + 1)} data-testid="capacity-plus">+</Button>
            </div>
        </div>
    );
}
