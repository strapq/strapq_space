import { Slider } from '@/components/ui/slider';
import { Wallet } from 'lucide-react';

const naira = (n) => `₦${Math.round(Number(n) || 0).toLocaleString()}`;
export const upfrontAmount = (price, pct) => Math.round(((Number(price) || 0) * (Number(pct) || 0)) / 100);

/**
 * Driver: % of the price the sender should pay before pickup (0 = none). Step 5 %.
 * Shows the naira amount for the current price.
 */
export function UpfrontSlider({ value = 0, onChange, price, className = '', testId = 'upfront-slider' }) {
    const pct = Number(value) || 0;
    return (
        <div className={`rounded-md border bg-muted/30 px-3 py-2 space-y-2 ${className}`} data-testid={testId}>
            <div className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-medium"><Wallet className="w-3.5 h-3.5 text-primary" />Upfront before pickup</span>
                <span className={pct ? 'font-semibold text-primary' : 'text-muted-foreground'} data-testid={`${testId}-value`}>
                    {pct ? `${pct}%${price ? ` · ${naira(upfrontAmount(price, pct))}` : ''}` : 'None'}
                </span>
            </div>
            <Slider value={[pct]} min={0} max={100} step={5} onValueChange={(v) => onChange?.(v[0])} aria-label="Upfront payment percentage" />
            <p className="text-[11px] text-muted-foreground">Optional. The sender agrees to it when they accept your price.</p>
        </div>
    );
}

/** Read-only badge: "30% upfront (₦1,500)". */
export function UpfrontBadge({ percent, price, amount, paid, className = '' }) {
    if (!percent) return null;
    const amt = amount ?? upfrontAmount(price, percent);
    return (
        <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${paid ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'} ${className}`}
            data-testid="upfront-badge">
            <Wallet className="w-3 h-3" />{percent}% upfront{amt ? ` (${naira(amt)})` : ''}{paid ? ' · paid' : ''}
        </span>
    );
}

export default UpfrontSlider;
