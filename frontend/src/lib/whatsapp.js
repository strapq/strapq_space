// WhatsApp share helpers — off-platform recipients usually only have a phone number.

/**
 * Normalise a phone number to the international digits WhatsApp expects (no "+").
 * Nigerian local numbers are converted: 0803 123 4567 → 2348031234567.
 * Returns null when the input doesn't look like a phone number.
 */
export function toWhatsAppNumber(phone) {
    if (!phone) return null;
    const raw = String(phone).trim();
    let digits = raw.replace(/\D/g, '');
    if (!digits) return null;
    if (raw.startsWith('+')) {
        // already international
    } else if (digits.startsWith('00')) {
        digits = digits.slice(2);
    } else if (digits.startsWith('234')) {
        // already Nigerian international
    } else if (digits.startsWith('0') && digits.length === 11) {
        digits = `234${digits.slice(1)}`;
    } else if (digits.length === 10 && /^[789]/.test(digits)) {
        digits = `234${digits}`;
    }
    // Nigerian numbers written as +2340803… — drop the trunk 0
    if (digits.startsWith('2340') && digits.length === 14) digits = `234${digits.slice(4)}`;
    return digits.length >= 10 && digits.length <= 15 ? digits : null;
}

export function trackingUrl(trackingCode) {
    return `${window.location.origin}/track/${trackingCode}`;
}

/** The message sent to the recipient: live tracking link + (when available) the delivery code. */
export function buildRecipientMessage({ trackingCode, deliveryCode, recipientName } = {}) {
    const hello = recipientName ? `Hello ${String(recipientName).split(' ')[0]},` : 'Hello,';
    const lines = [
        `${hello} your delivery is on the way with strapQ.`,
        '',
        `Track it live: ${trackingUrl(trackingCode)}`,
    ];
    if (deliveryCode) {
        lines.push(
            '',
            `Your delivery code: *${deliveryCode}*`,
            'Only give this code to the driver after you have received your items.',
        );
    } else {
        lines.push(
            '',
            "You'll get a delivery code once a driver is assigned. Only give it to the driver after you have received your items.",
        );
    }
    return lines.join('\n');
}

/** wa.me link: direct chat when we have a number, otherwise WhatsApp's generic share picker. */
export function whatsappShareUrl(phone, text) {
    const number = toWhatsAppNumber(phone);
    const q = `text=${encodeURIComponent(text || '')}`;
    return number ? `https://wa.me/${number}?${q}` : `https://wa.me/?${q}`;
}
