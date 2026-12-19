import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import {
    MapPin,
    Power,
    Navigation,
    Loader2,
    AlertCircle,
    CheckCircle2,
    RefreshCw,
    Truck,
} from 'lucide-react';

const timeAgo = (iso) => {
    if (!iso) return null;
    const secs = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
    if (secs < 60) return 'just now';
    const mins = Math.round(secs / 60);
    if (mins < 60) return `${mins} min ago`;
    return `${Math.round(mins / 60)} h ago`;
};

/**
 * Driver availability control.
 *   offline                       -> "Go Available"
 *   online                        -> "Available in {city}" + Refresh location / Go Offline
 *   busy + active trip            -> "On a trip"
 *   busy, trip finished           -> "Ready for New Trip" / Go Offline
 * Every "go available" action captures GPS so the server can resolve the city.
 */
export function AvailabilityCard({ availability, action, location, locationError, onChange }) {
    const status = availability?.status || 'offline';
    const activeTrip = availability?.active_trip;
    const city = availability?.city;
    const busy = Boolean(action);
    const activeCount = availability?.active_count || 0;
    const capacity = availability?.capacity || 1;

    let state = 'offline';
    if (status === 'online') state = 'available';
    else if (activeTrip) state = 'on_trip';
    else if (status === 'busy' || status === 'away') state = 'trip_done';

    const theme = {
        offline: {
            ring: 'border-slate-200',
            bg: 'bg-gradient-to-br from-slate-50 to-white',
            iconBg: 'bg-slate-100',
            icon: <Power className="w-5 h-5 text-slate-500" />,
            title: "You're offline",
            subtitle: 'Go available to start receiving delivery jobs in your city.',
        },
        available: {
            ring: 'border-emerald-200',
            bg: 'bg-gradient-to-br from-emerald-50 via-white to-teal-50',
            iconBg: 'bg-emerald-100',
            icon: <Navigation className="w-5 h-5 text-emerald-600" />,
            title: city ? `Available in ${city}` : 'Available',
            subtitle: activeCount > 0
                ? `Carrying ${activeCount} of ${capacity} orders · still taking jobs nearby`
                : `Looking for jobs near you${availability?.last_location_at ? ` · location updated ${timeAgo(availability.last_location_at)}` : ''}`,
        },
        on_trip: {
            ring: 'border-purple-200',
            bg: 'bg-gradient-to-br from-purple-50 to-white',
            iconBg: 'bg-purple-100',
            icon: <Truck className="w-5 h-5 text-purple-600" />,
            title: capacity > 1
                ? `Full · ${activeCount} of ${capacity} orders`
                : `On a trip${activeTrip ? ` · ${activeTrip.tracking_code}` : ''}`,
            subtitle: capacity > 1
                ? 'New offers pause until you finish one. Live location is shared with customers.'
                : 'Your live location is being shared with the customer.',
        },
        trip_done: {
            ring: 'border-amber-200',
            bg: 'bg-gradient-to-br from-amber-50 to-white',
            iconBg: 'bg-amber-100',
            icon: <CheckCircle2 className="w-5 h-5 text-amber-600" />,
            title: 'Delivery complete',
            subtitle: 'Ready for the next one? We will look for jobs from where you are now.',
        },
    }[state];

    const spinner = (mode) => (action === mode ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : null);

    return (
        <Card className={`rounded-sm overflow-hidden border ${theme.ring} ${theme.bg}`} data-testid="availability-card">
            <CardContent className="p-4 space-y-4">
                <div className="flex items-start gap-3">
                    <div className={`relative w-11 h-11 rounded-full flex items-center justify-center shrink-0 ${theme.iconBg}`}>
                        {theme.icon}
                        {state === 'available' && (
                            <span className="absolute -top-0.5 -right-0.5 flex h-3 w-3">
                                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                                <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500" />
                            </span>
                        )}
                    </div>
                    <div className="min-w-0 flex-1">
                        <div className="font-semibold leading-tight" data-testid="availability-title">{theme.title}</div>
                        <div className="text-sm text-muted-foreground mt-0.5">{theme.subtitle}</div>
                    </div>
                </div>

                {/* Actions */}
                {state === 'offline' && (
                    <Button
                        id="driver-go-available-btn"
                        className="w-full h-12 rounded-sm bg-emerald-600 hover:bg-emerald-700 text-base"
                        onClick={() => onChange('available')}
                        disabled={busy}
                    >
                        {spinner('available') || <MapPin className="w-5 h-5 mr-2" />}
                        Go Available
                    </Button>
                )}

                {state === 'trip_done' && (
                    <div className="grid grid-cols-3 gap-2">
                        <Button
                            id="driver-new-trip-btn"
                            className="col-span-2 h-12 rounded-sm bg-emerald-600 hover:bg-emerald-700"
                            onClick={() => onChange('new_trip')}
                            disabled={busy}
                        >
                            {spinner('new_trip') || <Navigation className="w-4 h-4 mr-2" />}
                            Ready for New Trip
                        </Button>
                        <Button
                            id="driver-go-offline-btn"
                            variant="outline"
                            className="h-12 rounded-sm"
                            onClick={() => onChange('offline')}
                            disabled={busy}
                        >
                            {spinner('offline')}
                            Offline
                        </Button>
                    </div>
                )}

                {state === 'available' && (
                    <div className="grid grid-cols-2 gap-2">
                        <Button
                            id="driver-refresh-location-btn"
                            variant="outline"
                            className="rounded-sm"
                            onClick={() => onChange('available')}
                            disabled={busy}
                        >
                            {spinner('available') || <RefreshCw className="w-4 h-4 mr-2" />}
                            Update my location
                        </Button>
                        <Button
                            id="driver-go-offline-btn"
                            variant="outline"
                            className="rounded-sm border-red-200 text-red-600 hover:bg-red-50"
                            onClick={() => onChange('offline')}
                            disabled={busy}
                        >
                            {spinner('offline') || <Power className="w-4 h-4 mr-2" />}
                            Go Offline
                        </Button>
                    </div>
                )}

                {/* Why the matcher may skip this driver */}
                {state !== 'offline' && availability?.issues?.length > 0 && (
                    <div className="rounded-sm border border-amber-200 bg-amber-50 p-3 space-y-1.5" data-testid="availability-issues">
                        {availability.issues.map((issue) => (
                            <div key={issue} className="flex items-start gap-2 text-sm text-amber-800">
                                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                                <span>{issue}</span>
                            </div>
                        ))}
                    </div>
                )}

                {locationError && (
                    <div className="text-sm text-red-600 flex items-start gap-2">
                        <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                        {locationError}
                    </div>
                )}

                {state === 'available' && (
                    <p className="text-[11px] text-muted-foreground">
                        Your location updates by itself while this page (or the strapQ Driver app) is open. Moved, or it looks wrong? Tap
                        "Update my location" to send your GPS position now — offers are matched from where you are.
                    </p>
                )}

                {location && state !== 'offline' && (
                    <div className="text-xs text-muted-foreground bg-white/70 border rounded-sm px-2 py-1.5 font-mono">
                        {location.lat.toFixed(4)}, {location.lng.toFixed(4)}
                        {location.speed ? ` · ${location.speed.toFixed(0)} km/h` : ''}
                    </div>
                )}
            </CardContent>
        </Card>
    );
}

export default AvailabilityCard;
