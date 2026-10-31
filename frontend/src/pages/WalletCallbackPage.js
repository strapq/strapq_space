import { useEffect, useRef, useState } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { CheckCircle2, Loader2, AlertCircle, Clock } from 'lucide-react';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const MAX_TRIES = 6;
const RETRY_MS = 3000;

/**
 * Paystack returns here after a wallet top-up (callback_url = /wallet/callback).
 * The server credits through the idempotent ledger, so polling verify is safe;
 * the webhook may also land first — either way the wallet is credited once.
 */
export default function WalletCallbackPage() {
    const [params] = useSearchParams();
    const reference = params.get('reference') || params.get('trxref');
    const [state, setState] = useState({ phase: reference ? 'checking' : 'error', message: reference ? null : 'Missing payment reference.' });
    const tries = useRef(0);

    useEffect(() => {
        if (!reference) return undefined;
        let timer;
        let alive = true;
        const check = async () => {
            tries.current += 1;
            try {
                const r = await axios.get(`${API}/wallet/verify/${encodeURIComponent(reference)}`);
                if (!alive) return;
                if (r.data.status === 'success') {
                    setState({ phase: 'success', balance: r.data.balance });
                    return;
                }
                if (tries.current < MAX_TRIES) timer = setTimeout(check, RETRY_MS);
                else setState({ phase: 'pending' });
            } catch (e) {
                if (alive) setState({ phase: 'error', message: apiError(e, 'We could not verify this payment.') });
            }
        };
        check();
        return () => { alive = false; clearTimeout(timer); };
    }, [reference]);

    const views = {
        checking: { icon: <Loader2 className="w-10 h-10 animate-spin text-primary" />, title: 'Confirming your payment…', body: 'This usually takes a few seconds.' },
        success: {
            icon: <div className="w-16 h-16 rounded-full bg-emerald-100 flex items-center justify-center"><CheckCircle2 className="w-9 h-9 text-emerald-600" /></div>,
            title: 'Wallet topped up',
            body: state.balance != null ? `New balance: NGN ${Number(state.balance).toLocaleString('en-NG', { minimumFractionDigits: 2 })}` : 'Your wallet has been credited.',
        },
        pending: { icon: <Clock className="w-10 h-10 text-amber-500" />, title: 'Payment still processing', body: 'Paystack has not confirmed it yet. Your wallet is credited automatically once it does.' },
        error: { icon: <AlertCircle className="w-10 h-10 text-red-500" />, title: 'Payment not confirmed', body: state.message },
    };
    const v = views[state.phase];

    return (
        <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-primary/10 via-background to-emerald-50">
            <Card className="w-full max-w-sm rounded-xl shadow-xl animate-in fade-in zoom-in-95 duration-300">
                <CardContent className="p-8 text-center space-y-3">
                    <div className="flex justify-center mb-2">{v.icon}</div>
                    <h1 className="font-heading font-bold text-xl">{v.title}</h1>
                    <p className="text-sm text-muted-foreground">{v.body}</p>
                    {reference && <p className="text-xs font-mono text-muted-foreground">{reference}</p>}
                    {state.phase !== 'checking' && (
                        <Link to="/wallet"><Button className="w-full rounded-sm mt-4" data-testid="back-to-wallet">Back to wallet</Button></Link>
                    )}
                </CardContent>
            </Card>
        </div>
    );
}
