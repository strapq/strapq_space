import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { InputOTP, InputOTPGroup, InputOTPSlot } from '@/components/ui/input-otp';
import { Package, KeyRound, Undo2, Hourglass, RefreshCw, Loader2, Play, CheckCircle2, AlertTriangle } from 'lucide-react';
import { toast } from 'sonner';
import { HandoverSteps } from '@/components/handover/HandoverSteps';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * Driver-side handover for one accepted job:
 *   matched     → declare pickup count → wait for vendor confirmation (→ in_transit)
 *   in_transit  → enter the recipient's 6-digit code (→ delivered)
 *   before pickup → release the job back to the pool
 * Legacy shortcuts (start / deliver without code) only render while REQUIRE_DELIVERY_CODE is off.
 */
export function DriverHandoverActions({ job, requireCode, onChanged, onDelivered }) {
    const h = job.handover || {};
    const [dialog, setDialog] = useState(null); // 'pickup' | 'code' | 'release' | null
    const [itemCount, setItemCount] = useState('');
    const [code, setCode] = useState('');
    const [codeError, setCodeError] = useState(null);
    const [reason, setReason] = useState('');
    const [busy, setBusy] = useState(null);

    const open = ['matched', 'in_transit'].includes(job.status);
    const beforePickup = open && !h.pickup_verified;
    const awaiting = beforePickup && h.awaiting_vendor_confirmation;

    const close = () => { setDialog(null); setCodeError(null); };

    const run = async (key, fn) => {
        setBusy(key);
        try { await fn(); } finally { setBusy(null); }
    };

    const declarePickup = () => run('pickup', async () => {
        const n = parseInt(itemCount, 10);
        if (!Number.isInteger(n) || n < 1) { toast.error('Enter how many items you are collecting'); return; }
        try {
            await axios.post(`${API}/orders/${job.id}/pickup`, { item_count: n });
            toast.success(`Count sent. Ask the vendor to confirm ${n} item(s).`);
            close();
            onChanged?.();
        } catch (e) { toast.error(apiError(e, 'Could not record pickup')); }
    });

    const submitCode = () => run('code', async () => {
        setCodeError(null);
        try {
            await axios.post(`${API}/orders/${job.id}/deliver`, { code });
            toast.success('Delivered! Code verified.');
            close();
            setCode('');
            onDelivered?.();
        } catch (e) {
            const s = e.response?.status;
            const msg = s === 423
                ? 'Too many wrong attempts — the code is locked. Ask the merchant to reissue a new code.'
                : s === 410
                    ? 'This code has expired. Ask the merchant to reissue a new code.'
                    : apiError(e, 'Code not accepted');
            setCodeError(msg);
            setCode('');
        }
    });

    const releaseJob = () => run('release', async () => {
        try {
            await axios.post(`${API}/driver/jobs/${job.id}/release`, { reason: reason || null });
            toast.info('Job released. It will be offered to another driver.');
            close();
            setReason('');
            onChanged?.();
        } catch (e) { toast.error(apiError(e, 'Could not release job')); }
    });

    // Legacy status updates (flag off only)
    const legacyStatus = (next) => run(next, async () => {
        try {
            await axios.put(`${API}/orders/${job.id}/status`, null, { params: { new_status: next } });
            if (next === 'delivered') { toast.success('Delivered!'); onDelivered?.(); }
            else { toast.success('Trip started'); onChanged?.(); }
        } catch (e) { toast.error(apiError(e, 'Failed to update status')); }
    });

    if (!open) return null;

    return (
        <div className="rounded-md border bg-gradient-to-br from-muted/60 to-background p-3 space-y-3" data-testid="driver-handover">
            <HandoverSteps status={job.status} handover={{ ...h, require_code: requireCode }} />

            {awaiting && (
                <div className="flex items-start gap-2 rounded-sm bg-amber-50 border border-amber-200 p-3 text-sm text-amber-800">
                    <Hourglass className="w-4 h-4 mt-0.5 flex-shrink-0" />
                    <div className="flex-1">
                        Waiting for the vendor to confirm <b>{h.pickup_driver_item_count}</b> item(s).
                        <div className="text-xs opacity-80">If the counts differ, recount together and resubmit.</div>
                    </div>
                </div>
            )}

            <div className="grid grid-cols-2 gap-2">
                {beforePickup && (
                    awaiting ? (
                        <>
                            <Button variant="outline" className="rounded-sm" onClick={() => { setItemCount(String(h.pickup_driver_item_count || '')); setDialog('pickup'); }} data-testid="recount-pickup-btn">
                                <Package className="w-4 h-4 mr-2" /> Recount
                            </Button>
                            <Button variant="outline" className="rounded-sm" onClick={onChanged} data-testid="refresh-handover-btn">
                                <RefreshCw className="w-4 h-4 mr-2" /> Check status
                            </Button>
                        </>
                    ) : (
                        <Button className="rounded-sm col-span-2 bg-blue-600 hover:bg-blue-700" onClick={() => setDialog('pickup')} data-testid="declare-pickup-btn">
                            <Package className="w-4 h-4 mr-2" /> Confirm pickup count
                        </Button>
                    )
                )}

                {!requireCode && job.status === 'matched' && (
                    <Button variant="outline" className="rounded-sm col-span-2" disabled={busy === 'in_transit'} onClick={() => legacyStatus('in_transit')} data-testid="legacy-start-btn">
                        {busy === 'in_transit' ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Play className="w-4 h-4 mr-2" /> Start trip without count</>}
                    </Button>
                )}

                {job.status === 'in_transit' && (
                    <Button className="rounded-sm col-span-2 bg-green-600 hover:bg-green-700" onClick={() => { setCode(''); setCodeError(null); setDialog('code'); }} data-testid="enter-code-btn">
                        <KeyRound className="w-4 h-4 mr-2" /> Enter delivery code
                    </Button>
                )}

                {!requireCode && job.status === 'in_transit' && (
                    <Button variant="outline" className="rounded-sm col-span-2" disabled={busy === 'delivered'} onClick={() => legacyStatus('delivered')} data-testid="complete-delivery-btn">
                        {busy === 'delivered' ? <Loader2 className="w-4 h-4 animate-spin" /> : <><CheckCircle2 className="w-4 h-4 mr-2" /> Mark delivered without code</>}
                    </Button>
                )}

                {beforePickup && (
                    <Button variant="ghost" className="rounded-sm col-span-2 text-red-600 hover:bg-red-50 hover:text-red-700" onClick={() => setDialog('release')} data-testid="release-job-btn">
                        <Undo2 className="w-4 h-4 mr-2" /> Release job
                    </Button>
                )}
            </div>

            {/* Pickup count */}
            <Dialog open={dialog === 'pickup'} onOpenChange={(o) => !o && close()}>
                <DialogContent className="max-w-sm">
                    <DialogHeader>
                        <DialogTitle>Pickup count</DialogTitle>
                        <DialogDescription>
                            Count the packages you are collecting. The vendor confirms the same number before the goods are released.
                        </DialogDescription>
                    </DialogHeader>
                    <Input
                        type="number" inputMode="numeric" min={1} autoFocus
                        className="text-center text-2xl font-heading font-bold h-14 rounded-sm"
                        placeholder="0" value={itemCount}
                        onChange={(e) => setItemCount(e.target.value.replace(/\D/g, ''))}
                        onKeyDown={(e) => e.key === 'Enter' && declarePickup()}
                        data-testid="pickup-count-input"
                    />
                    <DialogFooter>
                        <Button variant="outline" onClick={close}>Cancel</Button>
                        <Button onClick={declarePickup} disabled={busy === 'pickup' || !itemCount} data-testid="submit-pickup-btn">
                            {busy === 'pickup' ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Send count'}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            {/* Delivery code */}
            <Dialog open={dialog === 'code'} onOpenChange={(o) => !o && close()}>
                <DialogContent className="max-w-sm">
                    <DialogHeader>
                        <DialogTitle>Recipient&apos;s delivery code</DialogTitle>
                        <DialogDescription>
                            Ask the recipient for the 6-digit code from their email or tracking page. Only hand over the goods once it is accepted.
                        </DialogDescription>
                    </DialogHeader>
                    <div className="flex justify-center py-2">
                        <InputOTP maxLength={6} value={code} onChange={(v) => { setCode(v.replace(/\D/g, '')); setCodeError(null); }}
                            autoFocus inputMode="numeric" data-testid="delivery-code-input">
                            <InputOTPGroup>
                                {[0, 1, 2, 3, 4, 5].map((i) => (
                                    <InputOTPSlot key={i} index={i} className="h-12 w-11 text-xl font-heading font-bold" />
                                ))}
                            </InputOTPGroup>
                        </InputOTP>
                    </div>
                    {codeError && (
                        <div className="flex items-start gap-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded-sm p-2" role="alert">
                            <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" /> {codeError}
                        </div>
                    )}
                    <DialogFooter>
                        <Button variant="outline" onClick={close}>Cancel</Button>
                        <Button className="bg-green-600 hover:bg-green-700" onClick={submitCode} disabled={busy === 'code' || code.length !== 6} data-testid="submit-code-btn">
                            {busy === 'code' ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Verify & deliver'}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            {/* Release */}
            <Dialog open={dialog === 'release'} onOpenChange={(o) => !o && close()}>
                <DialogContent className="max-w-sm">
                    <DialogHeader>
                        <DialogTitle>Release this job?</DialogTitle>
                        <DialogDescription>
                            The order goes back to the pool and is offered to other drivers. You won&apos;t be offered it again.
                        </DialogDescription>
                    </DialogHeader>
                    <Textarea placeholder="Reason (optional) — e.g. vehicle issue" value={reason}
                        onChange={(e) => setReason(e.target.value)} className="rounded-sm" maxLength={255} />
                    <DialogFooter>
                        <Button variant="outline" onClick={close}>Keep job</Button>
                        <Button variant="destructive" onClick={releaseJob} disabled={busy === 'release'} data-testid="confirm-release-btn">
                            {busy === 'release' ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Release job'}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    );
}
