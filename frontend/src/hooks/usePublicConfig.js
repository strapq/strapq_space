import { useEffect, useState } from 'react';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Module-level cache: the flags are static per deploy, fetch once per page load.
let cached = null;
let inflight = null;

const DEFAULTS = { require_delivery_code: true, delivery_code_ttl_hours: 72, delivery_code_max_attempts: 5 };

export function fetchPublicConfig() {
    if (cached) return Promise.resolve(cached);
    if (!inflight) {
        inflight = axios.get(`${API}/config/public`)
            .then((r) => { cached = { ...DEFAULTS, ...r.data }; return cached; })
            // Fail safe: assume the strict (code-required) flow if the flag can't be read
            .catch(() => DEFAULTS)
            .finally(() => { inflight = null; });
    }
    return inflight;
}

/** Public feature flags (REQUIRE_DELIVERY_CODE, code TTL/attempts). */
export function usePublicConfig() {
    const [config, setConfig] = useState(cached);
    useEffect(() => {
        let alive = true;
        if (!cached) fetchPublicConfig().then((c) => { if (alive) setConfig(c); });
        return () => { alive = false; };
    }, []);
    return config || DEFAULTS;
}
