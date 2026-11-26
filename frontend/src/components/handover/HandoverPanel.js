import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { KeyRound, Eye, EyeOff, RotateCcw, Loader2, PackageCheck, ShieldCheck, Lock, Clock, Truck, Copy } from 'lucide-react';
import { toast } from 'sonner';
import { HandoverSteps } from '@/components/handover/HandoverSteps';
import { WhatsAppShareButton } from '@/components/orders/WhatsAppShareButton';
import { apiError } from '@/lib/apiError';
import { useFeatures } from '@/hooks/usePublicConfig';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const POLL_MS = 20000;

/**
 * Handover panel for logged-in parties on the tracking page.
 *   merchant/admin: confirm the driver's pickup count, view/reissue the delivery code
 *   recipient:      view the delivery code to read to the driver
 *   driver:         pointer to the driver app (the code is never shown to the carrier)
 * Renders nothing for non-parties (the endpoint returns 403).
 */
export function HandoverPanel({ orderId, onChanged }) {
    const [state, setState] = useState(null);
    const { whatsapp: whatsappEnabled } = useFeatures();   // #toggle (backend WHATSAPP_ENABLED)
    const [codeInfo, setCodeInfo] = useState(null);
    const [showCode, setShowCode] = useState(false);
    const [count, setCount] = useState('');
    const [busy, setBusy] = useState(null);

    const load = useCallback(async () => {
        try {
            const r = await axios.get(`${API}/orders/${orderId}/handover`);
            setState(r.data);
        } catch (e) {
            if ([401, 403, 404].includes(e.response?.status)) setState(false);
        }
    }, [orderId]);

    useEffect(() => { load(); }, [load]);

    // Merchant waits for the driver's count; poll while pickup is still open
    useEffect(() => {
        if (!state || state.pickup_verified || ['delivered', 'completed', 'cancelled'].includes(state.status)) return undefined;
        const t = setInterval(load, POLL_MS);
        return () => clearInterval(t);
    }, [state, load]);

    const fetchCode = async () => {
        setBusy('code');
        try {
            const r = await axios.get(`${API}/orders/${orderId}/delivery-code`);
            setCodeInfo(r.data);
            setShowCode(true);
        } catch (e) { toast.error(apiError(e, 'Could not load the delivery code')); }
        finally { setBusy(null); }
    };

    const confirmPickup = async () => {
        const n = parseInt(count, 10);
        if (!Number.isInteger(n) || n < 1) { toast.error('Enter the number of items handed over'); return; }
        setBusy('confirm');
        try {
            await axios.post(`${API}/orders/${orderId}/pickup/confirm`, { item_count: n });
            toast.success('Pickup confirmed — goods released to the driver.');
            setCount('');
            await load();
            onChanged?.();
        } catch (e) { toast.error(apiError(e, 'Could not confirm pickup'), { duration: 8000 }); }
        finally { setBusy(null); }
    };

    const reissue = async () => {
        setBusy('reissue');
        try {
            await axios.post(`${API}/orders/${orderId}/delivery-code/reissue`);
            toast.success('New delivery code issued and emailed to the recipient.');
            setCodeInfo(null);
            await fetchCode();
        } catch (e) { toast.error(apiError(e, 'Could not reissue the code')); }
        finally { setBusy(null); }
    };

    if (!state) return null;
    const closed = ['delivered', 'completed', 'cancelled'].includes(state.status);

    return (
        <section className="relative overflow-hidden border rounded-md p-5 mb-6 bg-gradient-to-br from-primary/5 via-background to-emerald-50/40" data-testid="handover-panel">
            <div className="flex items-center justify-between mb-4">
                <h4 className="font-heading font-bold flex items-center gap-2">
                    <ShieldCheck className="w-5 h-5 text-primary" /> Secure handover
                </h4>
                <Badge variant="outline" className="capitalize">{state.viewer_role}</Badge>
            </div>

            <HandoverSteps status={state.status} handover={state} className="mb-4" />

            {/* #toggle: WhatsApp share row shows only when features.whatsapp (backend WHATSAPP_ENABLED) */}
            {whatsappEnabled && ['merchant', 'admin'].includes(state.viewer_role) && !closed && state.tracking_code && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-sm border bg-card p-3 mb-3 text-sm" data-testid="whatsapp-share-row">
                    <span className="text-muted-foreground">
                        {state.recipient_phone
                            ? <>Send {state.recipient_name || 'the recipient'} the tracking link{state.can_view_code && state.require_code ? ' and delivery code' : ''}.</>
                            : 'Share the tracking link with the recipient.'}
                    </span>
                    <WhatsAppShareButton
                        trackingCode={state.tracking_code}
                        recipientPhone={state.recipient_phone}
                        recipientName={state.recipient_name}
                        deliveryCode={codeInfo?.status === 'active' ? codeInfo.code : undefined}
                        orderId={state.can_view_code && state.require_code ? orderId : undefined}
                    />
                </div>
            )}

            {state.viewer_role === 'driver' && !closed && (
                <div className="flex items-center justify-between gap-3 rounded-sm border bg-card p-3 text-sm">
                    <span className="flex items-center gap-2"><Truck className="w-4 h-4 text-primary" /> You&apos;re the driver on this order.</span>
                    <Link to="/driver"><Button size="sm" className="rounded-sm">Open driver app</Button></Link>
                </div>
            )}

            {state.can_confirm_pickup && (
                <div className="rounded-sm border border-amber-300 bg-amber-50 p-4 mb-3 animate-in fade-in slide-in-from-bottom-1" data-testid="confirm-pickup-card">
                    <div className="flex items-start gap-2 mb-3">
                        <PackageCheck className="w-5 h-5 text-amber-700 mt-0.5" />
                        <div>
                            <div className="font-medium text-amber-900">The driver is at pickup</div>
                            <div className="text-sm text-amber-800">
                                They counted <b>{state.pickup_driver_item_count}</b> item(s). Count what you hand over and enter it below — it must match.
                            </div>
                        </div>
                    </div>
                    <div className="flex gap-2">
                        <Input type="number" inputMode="numeric" min={1} placeholder="Items handed over"
                            value={count} onChange={(e) => setCount(e.target.value.replace(/\D/g, ''))}
                            onKeyDown={(e) => e.key === 'Enter' && confirmPickup()}
                            className="rounded-sm bg-white" data-testid="vendor-count-input" />
                        <Button onClick={confirmPickup} disabled={busy === 'confirm' || !count} className="rounded-sm" data-testid="vendor-confirm-btn">
                            {busy === 'confirm' ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Confirm'}
                        </Button>
                    </div>
                </div>
            )}

            {state.can_view_code && state.require_code && (
                <div className="rounded-sm border bg-card p-4" data-testid="delivery-code-card">
                    <div className="flex items-center justify-between mb-2">
                        <span className="text-sm font-medium flex items-center gap-2"><KeyRound className="w-4 h-4 text-primary" /> Delivery code</span>
                        {codeInfo?.attempts_left != null && codeInfo.status === 'active' && (
                            <span className="text-xs text-muted-foreground">{codeInfo.attempts_left} attempt(s) left</span>
                        )}
                    </div>

                    {!codeInfo || !showCode ? (
                        <Button variant="outline" className="w-full rounded-sm" onClick={fetchCode} disabled={busy === 'code'} data-testid="reveal-code-btn">
                            {busy === 'code' ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Eye className="w-4 h-4 mr-2" /> Show code</>}
                        </Button>
                    ) : codeInfo.status === 'active' ? (
                        <>
                            <div className="flex items-center justify-center gap-2 py-3">
                                {codeInfo.code.split('').map((d, i) => (
                                    <span key={i} className="w-10 h-12 rounded-md bg-primary/10 text-primary font-heading font-bold text-2xl flex items-center justify-center shadow-sm">{d}</span>
                                ))}
                            </div>
                            <div className="flex items-center justify-between text-xs text-muted-foreground">
                                <span className="flex items-center gap-1"><Clock className="w-3 h-3" />
                                    {codeInfo.expires_at ? `Expires ${new Date(codeInfo.expires_at).toLocaleString()}` : 'No expiry'}
                                </span>
                                <span className="flex gap-1">
                                    <Button variant="ghost" size="sm" className="h-7 px-2" onClick={() => { navigator.clipboard?.writeText(codeInfo.code); toast.success('Copied'); }}>
                                        <Copy className="w-3 h-3" />
                                    </Button>
                                    <Button variant="ghost" size="sm" className="h-7 px-2" onClick={() => setShowCode(false)}>
                                        <EyeOff className="w-3 h-3" />
                                    </Button>
                                </span>
                            </div>
                            <p className="text-xs text-muted-foreground mt-2">
                                Read this to the driver only when the goods are in your hands.
                            </p>
                        </>
                    ) : (
                        <div className="flex items-start gap-2 text-sm rounded-sm bg-muted p-3">
                            <Lock className="w-4 h-4 mt-0.5" />
                            <span>
                                {codeInfo.status === 'locked' && 'The code is locked after too many wrong attempts.'}
                                {codeInfo.status === 'expired' && 'The code has expired.'}
                                {codeInfo.status === 'used' && 'The code has been used.'}
                                {codeInfo.status === 'not_issued' && (codeInfo.detail || 'A code is issued once a driver is assigned.')}
                                {state.viewer_role === 'recipient' && ['locked', 'expired'].includes(codeInfo.status) && ' Ask the sender to issue a new one.'}
                            </span>
                        </div>
                    )}

                    {state.can_reissue_code && (
                        <Button variant="link" size="sm" className="px-0 mt-2 h-auto" onClick={reissue} disabled={busy === 'reissue'} data-testid="reissue-code-btn">
                            {busy === 'reissue' ? <Loader2 className="w-3 h-3 animate-spin mr-1" /> : <RotateCcw className="w-3 h-3 mr-1" />}
                            Reissue code
                        </Button>
                    )}
                </div>
            )}
        </section>
    );
}
