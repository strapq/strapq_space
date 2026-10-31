import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { InputOTP, InputOTPGroup, InputOTPSlot } from '@/components/ui/input-otp';
import { Package, MapPin, ArrowDown, KeyRound, ShieldCheck, CheckCircle2, AlertCircle, Loader2, Clock, Copy } from 'lucide-react';
import { toast } from 'sonner';
import { usePublicConfig } from '@/hooks/usePublicConfig';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Module-level so the card (and its inputs) doesn't remount on each render
function Shell({ children }) {
    return (
        <div className="min-h-screen bg-gradient-to-br from-primary/10 via-background to-emerald-50 flex flex-col">
            <nav className="px-6 py-4">
                <Link to="/" className="inline-flex items-center gap-2">
                    <div className="w-8 h-8 bg-primary rounded-sm flex items-center justify-center">
                        <Package className="w-5 h-5 text-primary-foreground" />
                    </div>
                    <span className="font-heading font-bold text-xl">strapQ</span>
                </Link>
            </nav>
            <main className="flex-1 flex items-start sm:items-center justify-center p-4">
                <Card className="w-full max-w-md rounded-xl shadow-xl border-primary/10 animate-in fade-in zoom-in-95 duration-300">
                    <CardContent className="p-6 sm:p-8">{children}</CardContent>
                </Card>
            </main>
        </div>
    );
}

/**
 * Public recipient page (link sent by SMS/WhatsApp/email for off-platform recipients).
 * Strict mode: shows the 6-digit delivery code to read to the driver at hand-over.
 * Legacy mode (REQUIRE_DELIVERY_CODE off): recipient may self-confirm with the PIN.
 */
export default function ConfirmPage() {
    const { token } = useParams();
    const { require_delivery_code: requireCode } = usePublicConfig();
    const [data, setData] = useState(null);
    const [error, setError] = useState(null);
    const [pin, setPin] = useState('');
    const [submitting, setSubmitting] = useState(false);

    useEffect(() => {
        document.title = 'Your delivery code | strapQ';
        axios.get(`${API}/confirm/${token}`)
            .then((r) => setData(r.data))
            .catch((e) => setError(e.response?.status === 410 ? 'This link has expired.' : 'This link is not valid.'));
    }, [token]);

    const confirmWithPin = async () => {
        setSubmitting(true);
        try {
            const r = await axios.post(`${API}/confirm/${token}`, { pin });
            setData({ status: 'already_confirmed', confirmed_at: r.data.confirmed_at });
            toast.success('Delivery confirmed. Thank you!');
        } catch (e) {
            toast.error(apiError(e, 'Could not confirm'));
            setPin('');
        } finally { setSubmitting(false); }
    };

    if (error) {
        return (
            <Shell>
                <div className="text-center py-6">
                    <AlertCircle className="w-12 h-12 mx-auto text-red-500 mb-4" />
                    <h1 className="font-heading font-bold text-xl mb-2">{error}</h1>
                    <p className="text-muted-foreground text-sm">Ask the sender for a new link or your tracking code.</p>
                </div>
            </Shell>
        );
    }

    if (!data) {
        return <Shell><div className="py-12 flex justify-center"><Loader2 className="w-8 h-8 animate-spin text-primary" /></div></Shell>;
    }

    if (data.status === 'already_confirmed') {
        return (
            <Shell>
                <div className="text-center py-6">
                    <div className="w-16 h-16 mx-auto rounded-full bg-emerald-100 flex items-center justify-center mb-4">
                        <CheckCircle2 className="w-9 h-9 text-emerald-600" />
                    </div>
                    <h1 className="font-heading font-bold text-2xl mb-1">Delivery confirmed</h1>
                    {data.confirmed_at && <p className="text-muted-foreground text-sm">{new Date(data.confirmed_at).toLocaleString()}</p>}
                </div>
            </Shell>
        );
    }

    return (
        <Shell>
            <div className="text-center mb-6">
                <div className="inline-flex items-center gap-1.5 text-xs font-medium text-primary bg-primary/10 rounded-full px-3 py-1 mb-3">
                    <ShieldCheck className="w-3.5 h-3.5" /> Secure delivery
                </div>
                <h1 className="font-heading font-bold text-2xl">Hi {data.recipient_name || 'there'} 👋</h1>
                <p className="text-muted-foreground text-sm mt-1">A delivery is on its way to you.</p>
            </div>

            {(data.pickup || data.delivery) && (
                <div className="rounded-lg bg-muted/60 p-4 mb-6 text-sm space-y-1">
                    {data.pickup && <div className="flex gap-2"><MapPin className="w-4 h-4 text-emerald-600 flex-shrink-0 mt-0.5" /><span>{data.pickup}</span></div>}
                    {data.pickup && data.delivery && <ArrowDown className="w-4 h-4 text-muted-foreground ml-0" />}
                    {data.delivery && <div className="flex gap-2"><MapPin className="w-4 h-4 text-red-500 flex-shrink-0 mt-0.5" /><span>{data.delivery}</span></div>}
                </div>
            )}

            {requireCode || data.delivery_code ? (
                data.delivery_code ? (
                    <div className="text-center" data-testid="recipient-code">
                        <div className="text-sm font-medium flex items-center justify-center gap-2 mb-3">
                            <KeyRound className="w-4 h-4 text-primary" /> Your delivery code
                        </div>
                        <div className="flex justify-center gap-2 mb-3">
                            {data.delivery_code.split('').map((d, i) => (
                                <span key={i} className="w-11 h-14 rounded-lg bg-gradient-to-b from-primary/15 to-primary/5 border border-primary/20 text-primary font-heading font-bold text-3xl flex items-center justify-center shadow-sm animate-in fade-in slide-in-from-bottom-2 duration-500 fill-mode-both"
                                    style={{ animationDelay: `${i * 60}ms` }}>
                                    {d}
                                </span>
                            ))}
                        </div>
                        <Button variant="ghost" size="sm" onClick={() => { navigator.clipboard?.writeText(data.delivery_code); toast.success('Copied'); }}>
                            <Copy className="w-3.5 h-3.5 mr-1" /> Copy
                        </Button>
                        <p className="text-sm text-muted-foreground mt-3">
                            {data.instructions || 'Give this code to the driver only after you have received your items.'}
                        </p>
                    </div>
                ) : (
                    <div className="text-center text-sm text-muted-foreground rounded-lg border border-dashed p-6">
                        <Clock className="w-6 h-6 mx-auto mb-2" />
                        Your delivery code will appear here once a driver is assigned. Check back soon.
                    </div>
                )
            ) : (
                <div className="text-center" data-testid="legacy-pin-form">
                    <div className="text-sm font-medium mb-3">Received your items? Enter the PIN you were sent.</div>
                    <div className="flex justify-center mb-4">
                        <InputOTP maxLength={6} value={pin} onChange={(v) => setPin(v.replace(/\D/g, ''))} inputMode="numeric">
                            <InputOTPGroup>
                                {[0, 1, 2, 3, 4, 5].map((i) => <InputOTPSlot key={i} index={i} className="h-12 w-11 text-xl font-heading font-bold" />)}
                            </InputOTPGroup>
                        </InputOTP>
                    </div>
                    <Button className="w-full rounded-sm" onClick={confirmWithPin} disabled={pin.length !== 6 || submitting}>
                        {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Confirm delivery'}
                    </Button>
                </div>
            )}

            <div className="mt-6 pt-4 border-t flex items-center justify-between text-xs text-muted-foreground">
                {data.order_tracking ? <Link to={`/track/${data.order_tracking}`} className="text-primary hover:underline">Track {data.order_tracking}</Link> : <span />}
                {data.expires_at && <span>Link valid until {new Date(data.expires_at).toLocaleDateString()}</span>}
            </div>
        </Shell>
    );
}
