import { CheckCircle2, Sparkles } from 'lucide-react';
import { cn } from '@/lib/utils';
import { useVehicleOptions } from '@/hooks/usePublicConfig';

// Illustrations live in /public/vehicles/<type>.jpg (bike shares the motorcycle picture)
export const vehicleImage = (type) => `/vehicles/${type === 'bike' ? 'motorcycle' : type}.jpg`;

const HINTS = {
    bicycle: 'Small parcels, short trips',
    motorcycle: 'Okada — fastest in traffic',
    tricycle: 'Keke — bulky market goods',
    car: 'Boxes & fragile items',
    minivan: 'Many boxes / passengers',
    van: 'Furniture, appliances',
    bus: 'Group / passenger trips',
    truck: 'Heavy & bulk loads',
    reefer_truck: 'Frozen & chilled goods',
    tanker: 'Liquids & fuel',
};

/**
 * Picture cards for choosing a vehicle type.
 *
 * Props:
 *   value      single mode: selected type ('' = any)
 *              multiple mode: array of selected types ([] = any)
 *   onChange   single: (type) => void      multiple: (types[]) => void
 *   multiple   let the user tick several vehicles (senders: "a keke OR a van is fine")
 *   allowAny   show an "Any vehicle" card first (senders); clears the selection
 *   types      optional subset of types to offer
 *   compact    smaller cards
 */
export function VehicleTypePicker({ value, onChange, multiple = false, allowAny = false, types, compact = false, className = '' }) {
    const options = useVehicleOptions().filter((o) => !types || types.includes(o.value));
    const selectedList = multiple ? (Array.isArray(value) ? value : (value ? [value] : [])) : [];
    const isSelected = (v) => (multiple ? selectedList.includes(v) : value === v);
    const noneSelected = multiple ? selectedList.length === 0 : !value;
    const toggle = (v) => {
        if (!multiple) { onChange(v); return; }
        onChange(selectedList.includes(v) ? selectedList.filter((x) => x !== v) : [...selectedList, v]);
    };
    const card = (key, selected, onClick, children, testId) => (
        <button
            key={key}
            type="button"
            onClick={onClick}
            aria-pressed={selected}
            data-testid={testId}
            className={cn(
                'relative flex flex-col items-center text-center rounded-xl border-2 bg-white transition-all p-2',
                selected ? 'border-primary ring-2 ring-primary/20 shadow-md' : 'border-border hover:border-primary/40 hover:shadow-sm',
            )}
        >
            {selected && <CheckCircle2 className="absolute top-1.5 right-1.5 w-4 h-4 text-primary" />}
            {children}
        </button>
    );

    return (
        <div className={cn('grid gap-2', compact ? 'grid-cols-3 sm:grid-cols-5' : 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-4', className)}>
            {allowAny && card('any', noneSelected, () => onChange(multiple ? [] : ''), (
                <>
                    <div className={cn('flex items-center justify-center w-full rounded-lg bg-primary/5', compact ? 'h-14' : 'h-20')}>
                        <Sparkles className="w-7 h-7 text-primary" />
                    </div>
                    <span className="mt-1.5 text-sm font-semibold">Any vehicle</span>
                    {!compact && <span className="text-[11px] text-muted-foreground leading-tight">Fastest pickup</span>}
                </>
            ), 'vehicle-any')}
            {options.map((o) => card(o.value, isSelected(o.value), () => toggle(o.value), (
                <>
                    <img
                        src={vehicleImage(o.value)}
                        alt={o.label}
                        loading="lazy"
                        className={cn('w-full object-contain', compact ? 'h-14' : 'h-20')}
                        onError={(e) => { e.currentTarget.style.visibility = 'hidden'; }}
                    />
                    <span className="mt-1.5 text-sm font-semibold leading-tight">{o.label}</span>
                    {!compact && HINTS[o.value] && (
                        <span className="text-[11px] text-muted-foreground leading-tight">{HINTS[o.value]}</span>
                    )}
                </>
            ), `vehicle-${o.value}`))}
        </div>
    );
}

export default VehicleTypePicker;

