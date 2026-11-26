import { useEffect, useState } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Plus, Store, MapPin, Star, Pencil, Trash2, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { apiError } from '@/lib/apiError';
import { NIGERIAN_STATES } from '@/lib/nigeria';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const EMPTY = { name: '', external_id: '', contact_name: '', phone: '', address: '', city: '', state: '', is_default: false };

/**
 * Stores = pickup locations. Single-vendor shops add their warehouse / branches;
 * marketplaces (Jumia / Konga style) add each vendor with their own vendor id
 * (external_id) so API shipments can reference them.
 */
export default function StoresPage() {
    const [stores, setStores] = useState([]);
    const [loading, setLoading] = useState(true);
    const [open, setOpen] = useState(false);
    const [editing, setEditing] = useState(null);
    const [form, setForm] = useState(EMPTY);
    const [saving, setSaving] = useState(false);

    const load = async () => {
        try {
            const res = await axios.get(`${API}/stores`);
            setStores(res.data.stores || []);
        } catch (error) {
            toast.error(apiError(error, 'Could not load stores'));
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, []);

    const startNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
    const startEdit = (s) => {
        setEditing(s);
        setForm({
            name: s.name || '', external_id: s.external_id || '', contact_name: s.contact_name || '',
            phone: s.phone || '', address: s.pickup?.address || '', city: s.pickup?.city || '',
            state: s.pickup?.state || '', is_default: !!s.is_default,
        });
        setOpen(true);
    };

    const save = async (e) => {
        e.preventDefault();
        if (!form.name || !(form.address || form.city)) {
            toast.error('Name and an address or city are required');
            return;
        }
        setSaving(true);
        const payload = { ...form, external_id: form.external_id || null, state: form.state || null };
        try {
            if (editing) {
                const { external_id, ...rest } = payload;   // external id is fixed once created
                await axios.patch(`${API}/stores/${editing.id}`, rest);
                toast.success('Store updated');
            } else {
                await axios.post(`${API}/stores`, payload);
                toast.success('Store added');
            }
            setOpen(false);
            load();
        } catch (error) {
            toast.error(apiError(error, 'Could not save store'));
        } finally {
            setSaving(false);
        }
    };

    const remove = async (s) => {
        if (!window.confirm(`Deactivate ${s.name}? Past orders keep their pickup details.`)) return;
        try {
            await axios.delete(`${API}/stores/${s.id}`);
            toast.success('Store deactivated');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Could not deactivate store'));
        }
    };

    const makeDefault = async (s) => {
        try {
            await axios.patch(`${API}/stores/${s.id}`, { is_default: true });
            load();
        } catch (error) {
            toast.error(apiError(error, 'Could not update store'));
        }
    };

    const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e?.target ? e.target.value : e }));

    return (
        <DashboardLayout>
            <div className="space-y-6" data-testid="stores-page">
                <div className="flex flex-wrap items-center justify-between gap-4">
                    <div>
                        <h1 className="text-2xl font-heading font-bold">Stores & Pickups</h1>
                        <p className="text-muted-foreground text-sm">
                            Where riders collect your parcels. Marketplaces: add each vendor with your own vendor ID.
                        </p>
                    </div>
                    <Button onClick={startNew} data-testid="add-store-btn"><Plus className="w-4 h-4 mr-2" />Add store</Button>
                </div>

                {loading ? (
                    <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin text-muted-foreground" /></div>
                ) : stores.length === 0 ? (
                    <Card>
                        <CardContent className="py-12 text-center space-y-3">
                            <Store className="w-10 h-10 mx-auto text-muted-foreground" />
                            <p className="font-medium">No stores yet</p>
                            <p className="text-sm text-muted-foreground">Add your shop or warehouse once and reuse it for every delivery and API call.</p>
                            <Button onClick={startNew}><Plus className="w-4 h-4 mr-2" />Add your first store</Button>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                        {stores.map((s) => (
                            <Card key={s.id} data-testid={`store-${s.id}`}>
                                <CardHeader className="pb-2">
                                    <div className="flex items-start justify-between gap-2">
                                        <div className="min-w-0">
                                            <CardTitle className="text-base truncate">{s.name}</CardTitle>
                                            {s.external_id && <CardDescription>Vendor ID: <code>{s.external_id}</code></CardDescription>}
                                        </div>
                                        {s.is_default && <Badge><Star className="w-3 h-3 mr-1" />Default</Badge>}
                                    </div>
                                </CardHeader>
                                <CardContent className="space-y-3 text-sm">
                                    <div className="flex gap-2 text-muted-foreground">
                                        <MapPin className="w-4 h-4 mt-0.5 shrink-0" />
                                        <span>{[s.pickup?.address, s.pickup?.city, s.pickup?.state].filter(Boolean).join(', ') || '—'}</span>
                                    </div>
                                    {s.pickup?.lat == null && (
                                        <p className="text-xs text-amber-600">We couldn't pin this address on the map. Add the street and area so riders can be matched.</p>
                                    )}
                                    {(s.contact_name || s.phone) && (
                                        <p className="text-muted-foreground">{[s.contact_name, s.phone].filter(Boolean).join(' · ')}</p>
                                    )}
                                    <div className="flex gap-2 pt-1">
                                        <Button size="sm" variant="outline" onClick={() => startEdit(s)}><Pencil className="w-3 h-3 mr-1" />Edit</Button>
                                        {!s.is_default && <Button size="sm" variant="ghost" onClick={() => makeDefault(s)}>Make default</Button>}
                                        <Button size="sm" variant="ghost" className="ml-auto text-destructive" onClick={() => remove(s)}><Trash2 className="w-3 h-3" /></Button>
                                    </div>
                                </CardContent>
                            </Card>
                        ))}
                    </div>
                )}
            </div>

            <Dialog open={open} onOpenChange={setOpen}>
                <DialogContent className="max-w-lg">
                    <DialogHeader><DialogTitle>{editing ? 'Edit store' : 'Add store'}</DialogTitle></DialogHeader>
                    <form onSubmit={save} className="space-y-3">
                        <div className="grid grid-cols-2 gap-3">
                            <div className="col-span-2 space-y-1">
                                <Label>Store / vendor name *</Label>
                                <Input value={form.name} onChange={set('name')} placeholder="Ikeja warehouse" />
                            </div>
                            <div className="space-y-1">
                                <Label>Your vendor ID</Label>
                                <Input value={form.external_id} onChange={set('external_id')} disabled={!!editing} placeholder="Optional, e.g. V-1023" />
                            </div>
                            <div className="space-y-1">
                                <Label>Contact phone</Label>
                                <Input value={form.phone} onChange={set('phone')} placeholder="0803 000 0000" />
                            </div>
                            <div className="col-span-2 space-y-1">
                                <Label>Contact name</Label>
                                <Input value={form.contact_name} onChange={set('contact_name')} />
                            </div>
                            <div className="col-span-2 space-y-1">
                                <Label>Pickup address *</Label>
                                <Input value={form.address} onChange={set('address')} placeholder="12 Allen Avenue" />
                            </div>
                            <div className="space-y-1">
                                <Label>City / area</Label>
                                <Input value={form.city} onChange={set('city')} placeholder="Ikeja" />
                            </div>
                            <div className="space-y-1">
                                <Label>State</Label>
                                <Select value={form.state || undefined} onValueChange={set('state')}>
                                    <SelectTrigger><SelectValue placeholder="Select state" /></SelectTrigger>
                                    <SelectContent>
                                        {NIGERIAN_STATES.map((st) => <SelectItem key={st} value={st}>{st}</SelectItem>)}
                                    </SelectContent>
                                </Select>
                            </div>
                        </div>
                        <label className="flex items-center gap-2 text-sm">
                            <input type="checkbox" checked={form.is_default} onChange={(e) => setForm((f) => ({ ...f, is_default: e.target.checked }))} />
                            Use as my default pickup
                        </label>
                        <DialogFooter>
                            <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
                            <Button type="submit" disabled={saving}>{saving && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Save</Button>
                        </DialogFooter>
                    </form>
                </DialogContent>
            </Dialog>
        </DashboardLayout>
    );
}

