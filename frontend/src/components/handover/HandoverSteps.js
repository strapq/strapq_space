import { Package, KeyRound, CheckCircle2, Hourglass } from 'lucide-react';

/**
 * Two-step handover progress: vendor-confirmed pickup count → recipient code at drop-off.
 * `handover` is the summary embedded in order/job payloads (routers/handover.py:handover_summary).
 */
export function HandoverSteps({ status, handover, className = '' }) {
    const h = handover || {};
    const delivered = ['delivered', 'completed'].includes(status);
    const steps = [
        {
            key: 'pickup',
            icon: h.awaiting_vendor_confirmation ? Hourglass : Package,
            label: 'Pickup count',
            hint: h.pickup_verified
                ? `${h.pickup_item_count ?? ''} item(s) released`
                : h.awaiting_vendor_confirmation
                    ? `Vendor to confirm ${h.pickup_driver_item_count} item(s)`
                    : 'Driver counts items at pickup',
            state: h.pickup_verified ? 'done' : h.awaiting_vendor_confirmation ? 'waiting' : 'todo',
        },
        {
            key: 'code',
            icon: KeyRound,
            label: h.require_code === false ? 'Drop-off' : 'Recipient code',
            hint: delivered ? 'Delivered' : h.require_code === false ? 'Confirm at drop-off' : '6-digit code at drop-off',
            state: delivered ? 'done' : h.pickup_verified || status === 'in_transit' ? 'active' : 'todo',
        },
    ];

    const tone = {
        done: 'bg-emerald-500 border-emerald-500 text-white',
        waiting: 'bg-amber-100 border-amber-400 text-amber-700 animate-pulse',
        active: 'bg-primary border-primary text-primary-foreground',
        todo: 'bg-muted border-muted-foreground/30 text-muted-foreground',
    };

    return (
        <div className={`flex items-start gap-2 ${className}`} data-testid="handover-steps">
            {steps.map((s, i) => {
                const Icon = s.state === 'done' ? CheckCircle2 : s.icon;
                return (
                    <div key={s.key} className="flex items-start gap-2 flex-1 min-w-0">
                        <div className={`w-8 h-8 rounded-full border-2 flex items-center justify-center flex-shrink-0 transition-all duration-300 ${tone[s.state]}`}>
                            <Icon className="w-4 h-4" />
                        </div>
                        <div className="min-w-0">
                            <div className="text-xs font-semibold leading-tight">{s.label}</div>
                            <div className="text-[11px] text-muted-foreground leading-tight truncate">{s.hint}</div>
                        </div>
                        {i < steps.length - 1 && (
                            <div className={`hidden sm:block flex-1 h-0.5 mt-4 mx-1 rounded transition-colors ${s.state === 'done' ? 'bg-emerald-400' : 'bg-muted'}`} />
                        )}
                    </div>
                );
            })}
        </div>
    );
}
