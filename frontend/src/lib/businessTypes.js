// Business types depend on who you are: merchants pick their industry,
// logistics providers pick a specialty that matches the services they offer.
// Shared by registration and the profile page so both stay aligned.

export const MERCHANT_TYPES = [
    { value: 'ecommerce', label: 'E-Commerce' },
    { value: 'retail', label: 'Retail' },
    { value: 'fmcg', label: 'FMCG / Consumer Goods' },
    { value: 'food_beverage', label: 'Food & Beverage' },
    { value: 'agriculture', label: 'Agriculture' },
    { value: 'manufacturing', label: 'Manufacturing' },
    { value: 'pharmaceutical', label: 'Pharmaceutical' },
    { value: 'other', label: 'Other' },
];

export const TRANSPORT_TYPES = [
    { value: 'courier', label: 'Courier / Last-mile delivery' },
    { value: 'haulage', label: 'Haulage / Freight (trucks)' },
    { value: 'cold_chain_transport', label: 'Cold-chain transport' },
];

export const STORAGE_TYPES = [
    { value: 'warehouse_3pl', label: 'Warehouse / 3PL' },
    { value: 'cold_storage', label: 'Cold storage' },
    { value: 'fulfilment', label: 'Dark store / Fulfilment centre' },
];

export const INTEGRATED_TYPE = { value: 'integrated', label: 'Integrated logistics (move + store)' };

/**
 * Grouped options for a <select>: [{ group, options: [...] }].
 * Providers only see specialties for the services they ticked.
 */
export function businessTypeGroups(role, { transport = false, storage = false } = {}) {
    if (role === 'merchant') return [{ group: null, options: MERCHANT_TYPES }];
    if (role !== 'provider') return [];
    const groups = [];
    if (transport && storage) groups.push({ group: null, options: [INTEGRATED_TYPE] });
    if (transport) groups.push({ group: 'Transportation', options: TRANSPORT_TYPES });
    if (storage) groups.push({ group: 'Storage', options: STORAGE_TYPES });
    return groups;
}

const ALL = [...MERCHANT_TYPES, ...TRANSPORT_TYPES, ...STORAGE_TYPES, INTEGRATED_TYPE,
    { value: 'logistics', label: 'Logistics / 3PL' }]; // legacy value

export const businessTypeLabel = (value) =>
    ALL.find(t => t.value === value)?.label || value || '';
