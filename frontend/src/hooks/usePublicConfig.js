import { useEffect, useState } from 'react';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Module-level cache: the flags are static per deploy, fetch once per page load.
let cached = null;
let inflight = null;

// Fallback vehicle catalogue (mirrors backend services/vehicle_class.py) for when the API is unreachable
const FALLBACK_VEHICLES = {
    vehicle_types: ['bicycle', 'motorcycle', 'tricycle', 'car', 'minivan', 'van', 'bus', 'truck', 'reefer_truck', 'tanker'],
    vehicle_labels: {
        bicycle: 'Bicycle', bike: 'Motorbike (Okada)', motorcycle: 'Motorbike (Okada)', tricycle: 'Tricycle (Keke)',
        car: 'Car', minivan: 'Minivan', van: 'Van', bus: 'Bus', truck: 'Truck',
        reefer_truck: 'Refrigerated truck', tanker: 'Tanker', drone: 'Drone',
    },
    seated_types: ['bus'],
    fuel_types: [
        { value: 'petrol', label: 'Petrol' }, { value: 'diesel', label: 'Diesel' },
        { value: 'cng', label: 'CNG (gas)' }, { value: 'electric', label: 'Electric' },
        { value: 'hybrid', label: 'Hybrid (petrol + electric)' }, { value: 'other', label: 'Other' },
    ],
    pedal_types: ['bicycle'],
    size_classes: [],
    type_defaults: {},
};

const DEFAULTS = {
    require_delivery_code: true,
    delivery_code_ttl_hours: 72,
    delivery_code_max_attempts: 5,
    // Launch-phase flags: fail closed (Phase 2 features hidden) if the config can't be read
    // #toggle whatsapp: driven by backend WHATSAPP_ENABLED (off until WhatsApp notifications work)
    features: { providers: false, storage: false, fleet: false, iot: false, storage_listings: false, whatsapp: false },
    vehicles: FALLBACK_VEHICLES,
};

export function fetchPublicConfig() {
    if (cached) return Promise.resolve(cached);
    if (!inflight) {
        inflight = axios.get(`${API}/config/public`)
            .then((r) => {
                cached = {
                    ...DEFAULTS,
                    ...r.data,
                    features: { ...DEFAULTS.features, ...(r.data?.features || {}) },
                    vehicles: { ...FALLBACK_VEHICLES, ...(r.data?.vehicles || {}) },
                };
                return cached;
            })
            // Fail safe: assume the strict (code-required) flow if the flag can't be read
            .catch(() => DEFAULTS)
            .finally(() => { inflight = null; });
    }
    return inflight;
}

/** Public config: delivery-code flags, launch-phase feature flags, vehicle catalogue. */
export function usePublicConfig() {
    const [config, setConfig] = useState(cached);
    useEffect(() => {
        let alive = true;
        if (!cached) fetchPublicConfig().then((c) => { if (alive) setConfig(c); });
        return () => { alive = false; };
    }, []);
    return config || DEFAULTS;
}

/** Launch-phase feature flags: { providers, storage, fleet, iot, storage_listings, whatsapp }. */
export function useFeatures() {
    return usePublicConfig().features;
}

/**
 * Vehicle options for selects: [{ value, label }]. `bike` is folded into
 * `motorcycle` (same thing) and drones are excluded from road deliveries.
 */
export function useVehicleOptions({ includeDrone = false } = {}) {
    const { vehicles } = usePublicConfig();
    const labels = vehicles.vehicle_labels || FALLBACK_VEHICLES.vehicle_labels;
    return (vehicles.vehicle_types || FALLBACK_VEHICLES.vehicle_types)
        .filter((t) => t !== 'bike' && (includeDrone || t !== 'drone'))
        .map((t) => ({ value: t, label: labels[t] || t }));
}
