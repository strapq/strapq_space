// /storage/requests — storage owner's inbox: accept (may need the monthly subscription) or decline.
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import { Inbox, Loader2, Check, X, Phone, MessageCircle, Mail, Wallet, Warehouse } from 'lucide-react';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { apiError } from '@/lib/apiError';
import { API, naira, fmtDate, waLink } from '@/components/storage/storageShared';

const STATUS_TONE = {
    pending: 'bg-amber-100 text-amber-800 border-amber-200',
    accepted: 'bg-blue-100 text-blue-800 border-blue-200',
    active: 'bg-green-100 text-green-800 border-green-200',
    expired: 'bg-orange-100 text-orange-800 border-orange-200',
    declined: 'bg-muted text-muted-foreground',
    cancelled: 'bg-muted text-muted-foreground',
};

export default function StorageRequestsPage() {
    const [tab, setTab] = useState('pending');
    const [requests, setRequests] = useState([]);
    const [loading, setLoading] = useState(true);
    const [busy, setBusy] = useState(null);
    const [confirm, setConfirm] = useState(null);       // request needing payment confirmation
    const [shortfall, setShortfall] = useState(null);   // 402 details
    const [decline, setDecline] = useState(null);
    const [reason, setReason] = useState('');

    const load = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/storage/requests/received`);
            setRequests(res.data.requests || []);
        } catch (error) {
            toast.error(apiError(error, 'Failed to load requests'));
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);

    const doAccept = async (r) => {
        setBusy(r.id);
        try {
            const res = await axios.post(`${API}/storage/requests/${r.id}/accept`);
            toast.success(res.data.charged > 0
                ? `Accepted — ${naira(res.data.charged)} subscription paid from your wallet`
                : 'Accepted — the renter has been asked to pay. Contacts unlock once they pay.');
            setConfirm(null);
            setTab('accepted');
            load();
        } catch (error) {
            const d = error?.response?.data?.detail;
            if (error?.response?.status === 402 && d?.code === 'subscription_required') {
                setConfirm(null);
                setShortfall(d);
            } else {
                toast.error(apiError(error, 'Could not accept'));
            }
        } finally {
            setBusy(null);
        }
    };

    const accept = (r) => {
        if (r.billing?.next_accept_requires_payment) setConfirm(r);
        else doAccept(r);
    };

    const doDecline = async () => {
        if (!decline) return;
        setBusy(decline.id);
        try {
            await axios.post(`${API}/storage/requests/${decline.id}/decline`, { reason: reason.trim() || null });
            toast.success('Request declined');
            setDecline(null);
            setReason('');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Could not decline'));
        } finally {
            setBusy(null);
        }
    };

    const shown = requests.filter((r) => (tab === 'pending' ? r.status === 'pending'
        : tab === 'accepted' ? ['accepted', 'active', 'expired'].includes(r.status) : ['declined', 'cancelled'].includes(r.status)));
    const count = (s) => requests.filter((r) => r.status === s).length;

    return (
        <DashboardLayout>
            <div className="space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="storage-requests-title">Storage requests</h1>
                        <p className="text-muted-foreground mt-1">Businesses asking for space in your listings.</p>
                    </div>
                    <Button variant="outline" className="rounded-sm" asChild>
                        <Link to="/storage/listings"><Warehouse className="w-4 h-4 mr-2" /> My listings</Link>
                    </Button>
                </div>

                <Tabs value={tab} onValueChange={setTab}>
                    <TabsList>
                        <TabsTrigger value="pending">New {count('pending') > 0 && `(${count('pending')})`}</TabsTrigger>
                        <TabsTrigger value="accepted">Accepted</TabsTrigger>
                        <TabsTrigger value="closed">Closed</TabsTrigger>
                    </TabsList>
                </Tabs>

                {loading ? (
                    <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>
                ) : shown.length === 0 ? (
                    <Card className="rounded-sm">
                        <CardContent className="py-12 text-center">
                            <Inbox className="w-10 h-10 mx-auto text-muted-foreground mb-3" />
                            <p className="font-medium">Nothing here yet</p>
                            <p className="text-sm text-muted-foreground mt-1">Published listings with clear photos get the most requests.</p>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="space-y-3">
                        {shown.map((r) => (
                            <RequestCard key={r.id} r={r} busy={busy === r.id}
                                onAccept={() => accept(r)} onDecline={() => { setDecline(r); setReason(''); }} />
                        ))}
                    </div>
                )}
            </div>

            {/* Confirm paying the subscription */}
            <Dialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
                <DialogContent className="max-w-md">
                    <DialogHeader>
                        <DialogTitle className="font-heading">Subscription needed</DialogTitle>
                        <DialogDescription>
                            {confirm?.billing?.status === 'trial'
                                ? 'Your first customer was free. To accept another customer on this listing, start your monthly subscription.'
                                : 'Your free month has ended. Pay for a month to accept customers on this listing.'}
                        </DialogDescription>
                    </DialogHeader>
                    <div className="rounded-sm border p-3 text-sm space-y-1">
                        <p><b>{naira(confirm?.billing?.monthly_fee)}</b> for 30 days on “{confirm?.listing?.name}”, from your wallet.</p>
                        <p className="text-muted-foreground">Covers every customer you accept on this listing in that period.</p>
                    </div>
                    <div className="flex gap-2 justify-end">
                        <Button variant="outline" className="rounded-sm" onClick={() => setConfirm(null)}>Not now</Button>
                        <Button className="rounded-sm" onClick={() => doAccept(confirm)} disabled={busy === confirm?.id} data-testid="confirm-pay-accept">
                            {busy === confirm?.id && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                            Pay {naira(confirm?.billing?.monthly_fee)} & accept
                        </Button>
                    </div>
                </DialogContent>
            </Dialog>

            {/* Not enough in the wallet */}
            <Dialog open={!!shortfall} onOpenChange={(o) => !o && setShortfall(null)}>
                <DialogContent className="max-w-md">
                    <DialogHeader>
                        <DialogTitle className="font-heading">Top up to accept</DialogTitle>
                        <DialogDescription>{shortfall?.message}</DialogDescription>
                    </DialogHeader>
                    <div className="rounded-sm border p-3 text-sm grid grid-cols-2 gap-1">
                        <span className="text-muted-foreground">Monthly fee</span><span className="text-right">{naira(shortfall?.monthly_fee)}</span>
                        <span className="text-muted-foreground">Wallet balance</span><span className="text-right">{naira(shortfall?.balance)}</span>
                        <span className="font-medium">Top up at least</span><span className="text-right font-medium">{naira(shortfall?.shortfall)}</span>
                    </div>
                    <div className="flex gap-2 justify-end">
                        <Button variant="outline" className="rounded-sm" onClick={() => setShortfall(null)}>Later</Button>
                        <Button className="rounded-sm" asChild>
                            <Link to="/wallet"><Wallet className="w-4 h-4 mr-2" /> Go to wallet</Link>
                        </Button>
                    </div>
                </DialogContent>
            </Dialog>

            {/* Decline */}
            <Dialog open={!!decline} onOpenChange={(o) => !o && setDecline(null)}>
                <DialogContent className="max-w-md">
                    <DialogHeader>
                        <DialogTitle className="font-heading">Decline request</DialogTitle>
                        <DialogDescription>Optionally tell {decline?.requester?.business_name || decline?.requester?.name} why.</DialogDescription>
                    </DialogHeader>
                    <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Fully booked until March" className="rounded-sm" maxLength={255} />
                    <div className="flex gap-2 justify-end">
                        <Button variant="outline" className="rounded-sm" onClick={() => setDecline(null)}>Cancel</Button>
                        <Button variant="destructive" className="rounded-sm" onClick={doDecline} disabled={busy === decline?.id}>Decline</Button>
                    </div>
                </DialogContent>
            </Dialog>
        </DashboardLayout>
    );
}

function RequestCard({ r, busy, onAccept, onDecline }) {
    const q = r.requester || {};
    const who = q.business_name || q.name || 'A business';
    return (
        <Card className="rounded-sm" data-testid={`storage-request-${r.id}`}>
            <CardContent className="p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                    <div className="flex gap-3 min-w-0">
                        {r.listing?.photo && <img src={r.listing.photo} alt="" className="w-14 h-14 rounded-sm object-cover shrink-0" />}
                        <div className="min-w-0">
                            <p className="font-medium truncate">{who} {q.verified && <Badge variant="outline" className="ml-1 rounded-sm text-[10px]">Verified</Badge>}</p>
                            <p className="text-sm text-muted-foreground truncate">for {r.listing?.name} · {fmtDate(r.created_at)}</p>
                        </div>
                    </div>
                    <Badge variant="outline" className={`rounded-sm capitalize ${STATUS_TONE[r.status] || ''}`}>{r.status}</Badge>
                </div>

                <div className="text-sm grid gap-1 sm:grid-cols-2">
                    <p><span className="text-muted-foreground">Goods:</span> {r.goods_description}</p>
                    <p><span className="text-muted-foreground">Space:</span> {r.space_sqm ? `${r.space_sqm} m²` : 'Whole space / not sure'}</p>
                    <p><span className="text-muted-foreground">From:</span> {r.start_date ? fmtDate(r.start_date) : 'Flexible'}</p>
                    <p><span className="text-muted-foreground">For:</span> {r.duration_months ? `${r.duration_months} month(s)` : 'Not specified'}</p>
                    {r.notes && <p className="sm:col-span-2"><span className="text-muted-foreground">Notes:</span> {r.notes}</p>}
                    {r.decline_reason && <p className="sm:col-span-2 text-muted-foreground">Declined: {r.decline_reason}</p>}
                </div>

                {r.payment && ['accepted', 'active', 'expired'].includes(r.status) && (
                    <div className="rounded-sm border p-3 text-sm flex flex-wrap gap-x-6 gap-y-1" data-testid="owner-rent-status">
                        <span><span className="text-muted-foreground">Rent:</span> {naira(r.payment.rent_per_period)} / {r.payment.billing_period === 'yearly' ? 'year' : 'month'}</span>
                        {r.status === 'accepted'
                            ? <span className="text-blue-700">Waiting for the renter to pay</span>
                            : <span><span className="text-muted-foreground">Paid until:</span> {fmtDate(r.payment.paid_until)}</span>}
                        {r.payment.total_rent_paid > 0 && <span><span className="text-muted-foreground">Received:</span> {naira(r.payment.total_rent_paid)} (in your wallet)</span>}
                    </div>
                )}

                {['active', 'expired'].includes(r.status) && (
                    <div className="rounded-sm border bg-green-50/50 dark:bg-green-950/20 p-3 text-sm flex flex-wrap gap-2 items-center">
                        <span className="font-medium mr-2">{q.name}</span>
                        {q.phone && <Button size="sm" variant="outline" className="rounded-sm h-8" asChild><a href={`tel:${q.phone}`}><Phone className="w-4 h-4 mr-1" />{q.phone}</a></Button>}
                        {q.whatsapp && (
                            <Button size="sm" variant="outline" className="rounded-sm h-8" asChild>
                                <a href={waLink(q.whatsapp, `Hello, this is about your strapQ storage request for ${r.listing?.name}.`)} target="_blank" rel="noreferrer">
                                    <MessageCircle className="w-4 h-4 mr-1" /> WhatsApp
                                </a>
                            </Button>
                        )}
                        {q.email && <Button size="sm" variant="outline" className="rounded-sm h-8" asChild><a href={`mailto:${q.email}`}><Mail className="w-4 h-4 mr-1" />Email</a></Button>}
                        {r.charged_amount > 0 && <span className="text-xs text-muted-foreground ml-auto">Subscription paid: {naira(r.charged_amount)}</span>}
                    </div>
                )}

                {r.status === 'pending' && (
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                        <p className="text-xs text-muted-foreground">
                            {r.billing?.next_accept_requires_payment
                                ? `Accepting needs the ${naira(r.billing.monthly_fee)}/month subscription`
                                : r.billing?.status === 'active' ? 'Covered by your active subscription' : 'Your first customer is free'}
                            {' · '}contact details unlock once the renter pays
                        </p>
                        <div className="flex gap-2">
                            <Button size="sm" variant="outline" className="rounded-sm" onClick={onDecline} disabled={busy}>
                                <X className="w-4 h-4 mr-1" /> Decline
                            </Button>
                            <Button size="sm" className="rounded-sm" onClick={onAccept} disabled={busy} data-testid="accept-storage-request">
                                {busy ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <Check className="w-4 h-4 mr-1" />} Accept
                            </Button>
                        </div>
                    </div>
                )}
            </CardContent>
        </Card>
    );
}

