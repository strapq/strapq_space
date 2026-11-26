// Nigerian states — mirrors backend/services/coverage.py NIGERIAN_STATES
export const NIGERIAN_STATES = [
    'Abia', 'Adamawa', 'Akwa Ibom', 'Anambra', 'Bauchi', 'Bayelsa', 'Benue', 'Borno',
    'Cross River', 'Delta', 'Ebonyi', 'Edo', 'Ekiti', 'Enugu', 'FCT', 'Gombe', 'Imo',
    'Jigawa', 'Kaduna', 'Kano', 'Katsina', 'Kebbi', 'Kogi', 'Kwara', 'Lagos', 'Nasarawa',
    'Niger', 'Ogun', 'Ondo', 'Osun', 'Oyo', 'Plateau', 'Rivers', 'Sokoto', 'Taraba',
    'Yobe', 'Zamfara',
];

// Static rate-card keys used when no specific route rate matches
export const INTRASTATE_KEY = '_intrastate';
export const INTERSTATE_KEY = '_interstate';

// Short "Lagos, Ogun +3" summary for cards
export const statesSummary = (states = [], max = 3) => {
    if (!states.length) return '';
    if (states.length === NIGERIAN_STATES.length) return 'Nationwide';
    const head = states.slice(0, max).join(', ');
    return states.length > max ? `${head} +${states.length - max}` : head;
};
