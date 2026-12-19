import { useEffect, useState } from 'react';
import axios from 'axios';
import { CheckCircle2, User, Users, History, Info } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * "Who receives it?" — the sender either confirms they're receiving it themselves (their own
 * account gets the delivery code) or gives the recipient's details. Recent recipients can be
 * picked in one tap, and we show whether the recipient already has a strapQ account
 * (then the code also appears in their app).
 */
export function RecipientSection({ formData, setFormData, user, onContactMode }) {
    const [recent, setRecent] = useState([]);
    const [lookup, setLookup] = useState(null);
    const self = !!formData.recipient_is_sender;

    useEffect(() => {
        axios.get(`${API}/recipients/recent`).then((r) => setRecent(r.data.recipients || [])).catch(() => {});
    }, []);

    // Debounced "is this recipient on strapQ?" check
    useEffect(() => {
        const phone = (formData.recipient_phone || '').trim();
        const email = (formData.recipient_email || '').trim();
        if (self || (phone.replace(/\D/g, '').length < 10 && !email.includes('@'))) { setLookup(null); return undefined; }
        const t = setTimeout(() => {
            axios.get(`${API}/recipients/lookup`, { params: { phone: phone || undefined, email: email || undefined } })
                .then((r) => setLookup(r.data)).catch(() => setLookup(null));
        }, 500);
        return () => clearTimeout(t);
    }, [formData.recipient_phone, formData.recipient_email, self]);

    const choose = (isSelf) => setFormData((p) => ({ ...p, recipient_is_sender: isSelf }));
    const pick = (r) => { onContactMode?.(r.phone ? 'phone' : 'email'); setFormData((p) => ({
        ...p,
        recipient_is_sender: false,
        recipient_name: r.name || '',
        recipient_phone: r.phone || '',
        recipient_email: r.phone ? '' : (r.email || ''),
        delivery_location: (p.delivery_location?.address || p.delivery_location?.city)
            ? p.delivery_location
            : { ...p.delivery_location, address: r.delivery_location?.address || '', city: r.delivery_location?.city || '', state: r.delivery_location?.state || p.delivery_location?.state || '' },
    })); };

    return (
        <div className="space-y-3" data-testid="recipient-section">
            <p className="text-sm font-medium">Who is receiving it?</p>
            <div className="grid grid-cols-2 gap-2" role="radiogroup">
                <button type="button" role="radio" aria-checked={!self} onClick={() => choose(false)} data-testid="recipient-someone-else"
                    className={`text-left rounded-lg border-2 p-3 ${!self ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/40'}`}>
                    <span className="flex items-center gap-2 text-sm font-semibold"><Users className="w-4 h-4" /> Someone else</span>
                    <span className="text-xs text-muted-foreground">A customer, friend or colleague</span>
                </button>
                <button type="button" role="radio" aria-checked={self} onClick={() => choose(true)} data-testid="recipient-is-me"
                    className={`text-left rounded-lg border-2 p-3 ${self ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/40'}`}>
                    <span className="flex items-center gap-2 text-sm font-semibold"><User className="w-4 h-4" /> I'm receiving it</span>
                    <span className="text-xs text-muted-foreground">The code comes to your account</span>
                </button>
            </div>

            {self ? (
                <div className="rounded-sm border bg-emerald-50/60 border-emerald-200 p-3 text-sm flex items-start gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />
                    <span>
                        You'll receive it: <b>{user?.full_name}</b>{user?.phone ? ` · ${user.phone}` : ''}.
                        Your delivery code will appear on your dashboard and in your email once a driver accepts.
                    </span>
                </div>
            ) : (
                <>
                    {recent.length > 0 && (
                        <div className="space-y-1.5">
                            <p className="text-xs text-muted-foreground flex items-center gap-1"><History className="w-3.5 h-3.5" /> Send to someone you've sent to before</p>
                            <div className="flex flex-wrap gap-1.5">
                                {recent.map((r) => (
                                    <button key={r.phone} type="button" onClick={() => pick(r)} data-testid="recent-recipient"
                                        className={`text-xs rounded-full border px-2.5 py-1 hover:bg-muted ${formData.recipient_phone === r.phone ? 'border-primary bg-primary/5' : ''}`}>
                                        {r.name || 'Recipient'} · {r.phone}
                                    </button>
                                ))}
                            </div>
                        </div>
                    )}
                    {lookup && (
                        lookup.is_you ? (
                            <p className="text-xs text-amber-700 flex items-center gap-1" data-testid="recipient-lookup">
                                <Info className="w-3.5 h-3.5" /> That's your own number — choose "I'm receiving it" instead.
                            </p>
                        ) : lookup.on_strapq ? (
                            <p className="text-xs text-emerald-700 flex items-center gap-1" data-testid="recipient-lookup">
                                <CheckCircle2 className="w-3.5 h-3.5" /> Recipient is on strapQ — the delivery code will also appear in their app.
                            </p>
                        ) : (
                            <p className="text-xs text-muted-foreground flex items-center gap-1" data-testid="recipient-lookup">
                                <Info className="w-3.5 h-3.5" /> {(formData.recipient_phone || '').trim()
                                    ? "Not on strapQ yet — once a driver accepts, share the tracking link (they unlock it with the last 4 digits of this phone and see the delivery code)."
                                    : "Not on strapQ yet — we'll email them the delivery code and a tracking link once a driver accepts."}
                            </p>
                        )
                    )}
                </>
            )}
        </div>
    );
}

export default RecipientSection;

