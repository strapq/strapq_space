import { useState } from 'react';
import axios from 'axios';
import { MessageCircle, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { buildRecipientMessage, toWhatsAppNumber, whatsappShareUrl } from '@/lib/whatsapp';
import { useFeatures } from '@/hooks/usePublicConfig';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * "Send to recipient on WhatsApp" — opens wa.me with the live tracking link and,
 * once a driver is assigned, the delivery code (with the "only after you have your
 * items" instruction).
 *
 * Props:
 *   trackingCode   (required)
 *   recipientPhone / recipientName  — off-platform recipient; without a phone the
 *                    generic WhatsApp share picker opens instead
 *   deliveryCode   — pass when the caller already has it
 *   orderId        — when set (and no deliveryCode), the code is looked up on click
 *                    via GET /api/orders/{id}/delivery-code (sender-side only)
 */
export function WhatsAppShareButton({
    trackingCode,
    recipientPhone,
    recipientName,
    deliveryCode,
    orderId,
    size = 'sm',
    variant = 'outline',
    className = '',
    label,
}) {
    const [busy, setBusy] = useState(false);
    // #toggle: hidden until WhatsApp notifications work — backend WHATSAPP_ENABLED → features.whatsapp
    const { whatsapp: whatsappEnabled } = useFeatures();
    if (!whatsappEnabled || !trackingCode) return null;
    const hasPhone = !!toWhatsAppNumber(recipientPhone);
    const text = label || (hasPhone ? 'Send to recipient on WhatsApp' : 'Share on WhatsApp');

    const share = async (e) => {
        e?.preventDefault?.();
        e?.stopPropagation?.();
        // Open synchronously so popup blockers allow it, then point it at wa.me
        const win = window.open('', '_blank');
        let code = deliveryCode || null;
        if (!code && orderId) {
            setBusy(true);
            try {
                const r = await axios.get(`${API}/orders/${orderId}/delivery-code`);
                if (r.data?.status === 'active' && r.data?.code) code = r.data.code;
            } catch {
                // No code yet / not permitted — share the tracking link only
            } finally {
                setBusy(false);
            }
        }
        const url = whatsappShareUrl(recipientPhone, buildRecipientMessage({ trackingCode, deliveryCode: code, recipientName }));
        if (win) {
            try { win.opener = null; } catch { /* ignore */ }
            win.location.href = url;
        } else {
            window.location.href = url;
        }
    };

    return (
        <Button
            type="button"
            size={size}
            variant={variant}
            className={`rounded-sm border-green-300 text-green-700 hover:bg-green-50 ${className}`}
            onClick={share}
            disabled={busy}
            title={hasPhone ? `WhatsApp ${recipientPhone}` : 'Share via WhatsApp'}
            data-testid="whatsapp-share-btn"
        >
            {busy ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <MessageCircle className="w-4 h-4 mr-1" />}
            {text}
        </Button>
    );
}

export default WhatsAppShareButton;
