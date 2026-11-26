import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { toast } from 'sonner';
import { Warehouse, CheckCircle2, XCircle, Ban, RotateCcw, Loader2, ShieldCheck, ShieldAlert, MapPin } from 'lucide-react';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const naira = (v) => (v || v === 0) ? `₦${Number(v).toLocaleString('en-NG')}` : '—';

const TABS = [
    { value: 'pending_review', label: 'To review' },
    { value: 'approved', label: 'Live' },
    { value: 'rejected', label: 'Rejected' },
    { value: 'suspended', label: 'Suspended' },
];

/** Admin: approve storage listings before they appear in the marketplace. */
export default function AdminStorageListingsPage() {
    const [tab, setTab] = useState('pending_review');
    const [data, setData] = useState({ listings: [], counts: {} });
    const [loading, setLoading] = useState(true);
    const [notes, setNotes] = useState({});
    const [busy, setBusy] = useState(null);

    const load = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/admin/storage-listings`, { params: { status: tab } });
            setData(res.data);
        } catch (error) {
            toast.error(apiError(error, 'Failed to load listings'));
        } finally {
            setLoading(false);
        }
    }, [tab]);

    useEffect(() => { load(); }, [load]);

    const review = async (l, action) => {
        const note = (notes[l.id] || '').trim();
        if (['reject', 'suspend'].includes(action) && !note) {
            toast.error('Write a note telling the owner why');
            return;
        }
        setBusy(`${l.id}:${action}`);
        try {
            await axios.post(`${API}/admin/storage-listings/${l.id}/review`, { action, notes: note || null });
            toast.success({ approve: 'Approved — listing is live', reject: 'Sent back to the owner', suspend: 'Listing suspended', reinstate: 'Back in the review queue' }[action]);
            load();
        } catch (error) {
            toast.error(apiError(error, 'Review failed'));
        } finally {
            setBusy(null);
        }
    };

    return (
        <AdminLayout>
            <div className="space-y-6">
                <div>
                    <h1 className="text-2xl font-heading font-bold flex items-center gap-2"><Warehouse className="w-6 h-6" />Storage listings</h1>
                    <p className="text-sm text-muted-foreground">Listings appear in the marketplace only after approval. The owner's identity must be verified first.</p>
                </div>

                <Tabs value={tab} onValueChange={setTab}>
                    <TabsList>
                        {TABS.map((t) => (
                            <TabsTrigger key={t.value} value={t.value}>
                                {t.label}{data.counts?.[t.value] ? ` (${data.counts[t.value]})` : ''}
                            </TabsTrigger>
                        ))}
                    </TabsList>
                </Tabs>

                {loading ? (
                    <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>
                ) : data.listings.length === 0 ? (
                    <Card><CardContent className="py-12 text-center text-muted-foreground">Nothing here.</CardContent></Card>
                ) : (
                    <div className="space-y-4">
                        {data.listings.map((l) => {
                            const ownerVerified = l.owner?.verification_status === 'verified';
                            return (
                                <Card key={l.id} data-testid={`admin-listing-${l.id}`}>
                                    <CardContent className="p-4 space-y-3">
                                        <div className="flex flex-wrap items-start justify-between gap-3">
                                            <div>
                                                <p className="font-semibold text-lg">{l.name}</p>
                                                <p className="text-sm text-muted-foreground flex items-center gap-1">
                                                    <MapPin className="w-3.5 h-3.5" />{[l.address, l.city, l.state].filter(Boolean).join(', ')}
                                                </p>
                                                <p className="text-sm">{l.type_label} · {l.floor_area_sqm} m² · {l.rental_mode === 'shared_slot' ? `${naira(l.price_per_slot)}/m²/month` : `${naira(l.price_per_month)}/month`}</p>
                                            </div>
                                            <div className="text-right text-sm">
                                                <p className="font-medium">{l.owner?.name}</p>
                                                <p className="text-muted-foreground">{l.owner?.email} · {l.owner?.phone}</p>
                                                {ownerVerified
                                                    ? <Badge className="bg-green-600 mt-1"><ShieldCheck className="w-3 h-3 mr-1" />Owner verified</Badge>
                                                    : <Badge variant="destructive" className="mt-1"><ShieldAlert className="w-3 h-3 mr-1" />Owner KYC: {l.owner?.verification_status || 'none'}</Badge>}
                                            </div>
                                        </div>
                                        <div className="flex gap-2 overflow-x-auto pb-1">
                                            {(l.photos || []).map((src, i) => (
                                                <a key={i} href={src} target="_blank" rel="noreferrer" className="shrink-0">
                                                    <img src={src} alt="" className="h-28 w-40 object-cover rounded-sm border" />
                                                </a>
                                            ))}
                                        </div>
                                        {l.description && <p className="text-sm whitespace-pre-line">{l.description}</p>}
                                        {l.missing?.length > 0 && <p className="text-xs text-amber-700">Incomplete: {l.missing.join(', ')}</p>}
                                        {l.review?.notes && <p className="text-xs text-muted-foreground">Last note: {l.review.notes}</p>}
                                        <Textarea
                                            rows={2}
                                            placeholder="Note to the owner (required to reject or suspend)"
                                            value={notes[l.id] || ''}
                                            onChange={(e) => setNotes((n) => ({ ...n, [l.id]: e.target.value }))}
                                        />
                                        <div className="flex flex-wrap gap-2">
                                            {tab !== 'approved' && tab !== 'suspended' && (
                                                <Button size="sm" onClick={() => review(l, 'approve')} disabled={!ownerVerified || !!busy}
                                                    title={ownerVerified ? '' : 'Verify the owner first (Verifications page)'} data-testid="approve-listing">
                                                    {busy === `${l.id}:approve` ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <CheckCircle2 className="w-4 h-4 mr-1" />}Approve
                                                </Button>
                                            )}
                                            {tab === 'pending_review' && (
                                                <Button size="sm" variant="outline" onClick={() => review(l, 'reject')} disabled={!!busy}>
                                                    <XCircle className="w-4 h-4 mr-1" />Request changes
                                                </Button>
                                            )}
                                            {tab !== 'suspended' && (
                                                <Button size="sm" variant="ghost" className="text-destructive" onClick={() => review(l, 'suspend')} disabled={!!busy}>
                                                    <Ban className="w-4 h-4 mr-1" />Suspend
                                                </Button>
                                            )}
                                            {['suspended', 'rejected'].includes(tab) && (
                                                <Button size="sm" variant="outline" onClick={() => review(l, 'reinstate')} disabled={!!busy}>
                                                    <RotateCcw className="w-4 h-4 mr-1" />Back to review
                                                </Button>
                                            )}
                                        </div>
                                    </CardContent>
                                </Card>
                            );
                        })}
                    </div>
                )}
            </div>
        </AdminLayout>
    );
}

