import { useEffect, useState } from 'react';
import { Timer } from 'lucide-react';

/** "2d 4h" / "3h 12m" / "08:41" until `to` (ISO). Ticks every second in the last hour, else every minute. */
export function formatLeft(ms) {
    if (ms <= 0) return null;
    const s = Math.floor(ms / 1000);
    const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
    if (d > 0) return `${d}d ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    return `${String(m).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}

export function Countdown({ to, label = 'Closes in', expiredLabel = 'Closed', className = '', testId = 'countdown' }) {
    const target = to ? new Date(to).getTime() : null;
    const [now, setNow] = useState(Date.now());

    useEffect(() => {
        if (!target) return undefined;
        const urgent = target - Date.now() < 3600 * 1000;
        const t = setInterval(() => setNow(Date.now()), urgent ? 1000 : 60000);
        return () => clearInterval(t);
    }, [target, now]);

    if (!target) return null;
    const left = formatLeft(target - now);
    const urgent = target - now < 3 * 3600 * 1000;
    return (
        <span data-testid={testId}
            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums ${!left
                ? 'bg-slate-100 text-slate-500' : urgent ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800'} ${className}`}>
            <Timer className="w-3 h-3" />{left ? `${label} ${left}` : expiredLabel}
        </span>
    );
}

export default Countdown;
