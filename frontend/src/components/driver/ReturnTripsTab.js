import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { NIGERIAN_STATES } from '@/lib/nigeria';
import { UpfrontSlider, UpfrontBadge } from '@/components/UpfrontSlider';
import { apiError } from '@/lib/apiError';
import { toast } from 'sonner';
import { Route, ArrowRight, Calendar, Loader2, Truck, XCircle } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const naira = (n) => `₦${Math.round(Number(n) || 0).toLocaleString()}`;
const today = () => new Date().toISOString().slice(0, 10);
const EMPTY = { origin_city: '', origin_state: '', destination_city: '', destination_state: '', cargo_types: ['non_perishable'],
    depart_date: '', depart_time: '', price: '', capacity_note: '', upfront_percent: 0 };

/** Driver: post return-trip availability on a state corridor (any vehicle). */
export function ReturnTripsTab() {
    const [data, setData] = useState(null);
    const [form, setForm] = useState(EMPTY);
    const [posting, setPosting] = useState(false);

    const load = useCallback(async () => {
        try {
            setData((await axios.get(`${API}/driver/return-trips`)).data);
        } catch (err) {
            toast.error(apiError(err, 'Could not load your return trips'));
            setData({ eligible: false, trips: [], cargo_options: [] });
        }
    }, []);
    useEffect(() => { load(); }, [load]);

    const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
    const toggleCargo = (v) => set('cargo_types', form.cargo_types.includes(v) ? form.cargo_types.filter((c) => c !== v) : [...form.cargo_types, v]);

    const submit = async (e) => {
        e.preventDefault();
        if (!form.origin_state || !form.destination_state || !form.depart_date) return toast.error('Add the corridor (states) and departure date');
        if (!form.cargo_types.length) return toast.error('Pick at least one kind of goods you can carry');
        setPosting(true);
        try {
            await axios.post(`${API}/driver/return-trips`, {
                ...form,
                price: form.price ? Number(form.price) : null,
                depart_time: form.depart_time || null,
                capacity_note: form.capacity_note || null,
            });
            toast.success('Return trip posted — senders on this corridor can book it');
            setForm(EMPTY);
            load();
        } catch (err) {
            toast.error(apiError(err, 'Could not post the return trip'));
        } finally {
            setPosting(false);
        }
    };

    const close = async (id) => {
        try { await axios.post(`${API}/driver/return-trips/${id}/close`); load(); } catch (err) { toast.error(apiError(err, 'Could not close it')); }
    };

    if (!data) return <div className="flex justify-center py-10"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>;
    if (!data.eligible) {
        return (
            <Card className="rounded-sm mt-4"><CardContent className="py-10 text-center space-y-2">
                <Truck className="w-10 h-10 mx-auto text-muted-foreground/50" />
                <h3 className="font-heading font-bold">Add your vehicle first</h3>
                <p className="text-xs text-muted-foreground max-w-xs mx-auto">{data.reason || 'Finish your vehicle setup to post return trips.'}</p>
            </CardContent></Card>
        );
    }

    const stateSelect = (key, placeholder) => (
        <Select value={form[key] || undefined} onValueChange={(v) => set(key, v)}>
            <SelectTrigger className="rounded-sm"><SelectValue placeholder={placeholder} /></SelectTrigger>
            <SelectContent>{NIGERIAN_STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
        </Select>
    );

    return (
        <div className="space-y-4 mt-4">
            <Card className="rounded-sm">
                <CardHeader className="pb-3"><CardTitle className="text-base flex items-center gap-2"><Route className="w-4 h-4 text-primary" />Post a return trip</CardTitle></CardHeader>
                <CardContent>
                    <form onSubmit={submit} className="space-y-3">
                        <div className="grid grid-cols-2 gap-2">
                            {stateSelect('origin_state', 'From state *')}
                            <Input placeholder="From city (optional)" value={form.origin_city} onChange={(e) => set('origin_city', e.target.value)} className="rounded-sm" />
                            {stateSelect('destination_state', 'To state *')}
                            <Input placeholder="To city (optional)" value={form.destination_city} onChange={(e) => set('destination_city', e.target.value)} className="rounded-sm" />
                        </div>
                        <div className="space-y-1.5">
                            <Label className="text-xs">What can you carry? *</Label>
                            <div className="flex flex-wrap gap-1.5">
                                {(data.cargo_options || []).map((c) => (
                                    <button key={c.value} type="button" onClick={() => toggleCargo(c.value)}
                                        className={`px-2.5 py-1 rounded-full text-xs border ${form.cargo_types.includes(c.value) ? 'bg-primary text-primary-foreground border-primary' : 'bg-background hover:bg-muted'}`}>
                                        {c.label}
                                    </button>
                                ))}
                            </div>
                        </div>
                        <div className="grid grid-cols-3 gap-2">
                            <div><Label className="text-[11px]">Date *</Label><Input type="date" min={today()} value={form.depart_date} onChange={(e) => set('depart_date', e.target.value)} className="rounded-sm" /></div>
                            <div><Label className="text-[11px]">Time (optional)</Label><Input type="time" value={form.depart_time} onChange={(e) => set('depart_time', e.target.value)} className="rounded-sm" /></div>
                            <div><Label className="text-[11px]">Price ₦ (optional)</Label><Input type="number" min="500" value={form.price} onChange={(e) => set('price', e.target.value)} className="rounded-sm" /></div>
                        </div>
                        <Input placeholder="Space available (e.g. half the van, 1 tonne)" value={form.capacity_note} onChange={(e) => set('capacity_note', e.target.value)} className="rounded-sm" />
                        <UpfrontSlider value={form.upfront_percent} onChange={(v) => set('upfront_percent', v)} price={Number(form.price) || 0} testId="return-trip-upfront" />
                        <Button type="submit" disabled={posting} className="w-full rounded-sm" data-testid="post-return-trip-btn">
                            {posting ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Post return trip'}
                        </Button>
                    </form>
                </CardContent>
            </Card>

            {(data.trips || []).map((t) => (
                <Card key={t.id} className="rounded-sm"><CardContent className="p-4 flex items-center justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                        <div className="flex items-center gap-2 font-semibold text-sm flex-wrap">
                            {t.origin_city || t.origin_state}<ArrowRight className="w-3.5 h-3.5 text-primary" />{t.destination_city || t.destination_state}
                            <Badge variant="outline" className="text-[10px]">{t.status}</Badge>
                            <UpfrontBadge percent={t.upfront_percent} price={t.price} />
                        </div>
                        <p className="text-xs text-muted-foreground flex items-center gap-1.5">
                            <Calendar className="w-3 h-3" />{t.depart_date}{t.depart_time ? ` · ${t.depart_time}` : ''}{t.price ? ` · ${naira(t.price)}` : ''}
                        </p>
                    </div>
                    {t.status === 'open' && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => close(t.id)}><XCircle className="w-4 h-4 mr-1" />Close</Button>}
                </CardContent></Card>
            ))}
        </div>
    );
}

export default ReturnTripsTab;
