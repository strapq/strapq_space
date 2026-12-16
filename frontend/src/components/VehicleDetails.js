import { Truck, Fuel, Users, Package } from 'lucide-react';

const FUEL = { petrol: 'Petrol', diesel: 'Diesel', cng: 'CNG', electric: 'Electric', hybrid: 'Hybrid', other: 'Other fuel' };
const GREEN = ['electric', 'cng', 'hybrid'];

/**
 * Public vehicle details of a driver (API `vehicle` / `details` objects from services/vehicle_public.py):
 * colour + make/model, PLATE, fuel / power source, seats (buses), body (trucks: open / closed).
 */
export function VehicleDetails({ vehicle, className = '', compact = false }) {
    if (!vehicle || !(vehicle.type || vehicle.plate || vehicle.make)) return null;
    const name = [vehicle.color, vehicle.make, vehicle.model].filter(Boolean).join(' ');
    const label = vehicle.label || (vehicle.type || '').replace(/_/g, ' ');
    const chip = 'inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] border';
    return (
        <div className={`flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground ${className}`} data-testid="vehicle-details">
            <span className="inline-flex items-center gap-1 text-foreground">
                <Truck className="w-3.5 h-3.5" />
                <span className="capitalize">{name || label}</span>
                {name && label && <span className="text-muted-foreground">· {label}</span>}
            </span>
            {vehicle.plate && <code className="bg-muted px-1.5 rounded font-semibold text-foreground" data-testid="vehicle-plate">{vehicle.plate}</code>}
            {vehicle.type === 'truck' && vehicle.body_type && (
                <span className={`${chip} bg-slate-50`} data-testid="vehicle-body"><Package className="w-3 h-3" />{vehicle.body_type === 'open' ? 'Open body' : 'Closed body'}</span>
            )}
            {vehicle.seats > 0 && vehicle.type === 'bus' && (
                <span className={`${chip} bg-slate-50`}><Users className="w-3 h-3" />{vehicle.seats} seats</span>
            )}
            {vehicle.fuel_type && vehicle.fuel_type !== 'none' && !compact && (
                <span className={`${chip} ${GREEN.includes(vehicle.fuel_type) ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-slate-50'}`}>
                    <Fuel className="w-3 h-3" />{FUEL[vehicle.fuel_type] || vehicle.fuel_type}
                </span>
            )}
        </div>
    );
}

export default VehicleDetails;
