import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { apiError } from '@/lib/apiError';
import { toast } from 'sonner';
import { Users, Star, Truck, Send, Pencil, Trash2, Check, X, Loader2, MapPin } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const AVAIL = {
    available: 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100',
    away: 'bg-amber-100 text-amber-700 hover:bg-amber-100',
    busy: 'bg-blue-100 text-blue-700 hover:bg-blue-100',
    offline: 'bg-slate-100 text-slate-600 hover:bg-slate-100',
};
const ago = (iso) => {
    if (!iso) return null;
    const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
    if (m < 60) return `${m} min ago`;
    if (m < 1440) return `${Math.round(m / 60)} h ago`;
    return `${Math.round(m / 1440)} d ago`;
};

/** Sender's saved drivers ("My Drivers"): rename, remove, or send a request straight to one. */
export default function MyDriversPage() {
    const navigate = useNavigate();
    const [drivers, setDrivers] = useState(null);
    const [editing, setEditing] = useState(null);
    const [name, setName] = useState('');
    const [busy, setBusy] = useState(null);

    const load = useCallback(async () => {
        try { setDrivers((await axios.get(`${API}/my-drivers`)).data.drivers || []); }
        catch (err) { toast.error(apiError(err, 'Could not load My Drivers')); setDrivers([]); }
    }, []);
    useEffect(() => {
        load();
        const t = setInterval(load, 30000);     // keep availability fresh
        return () => clearInterval(t);
    }, [load]);

    const rename = async (d) => {
        if (!name.trim()) return;
        setBusy(d.id);
        try {
            const res = await axios.patch(`${API}/my-drivers/${d.id}`, { preferred_name: name.trim() });
            setDrivers((list) => list.map((x) => (x.id === d.id ? res.data.driver : x)));
            setEditing(null);
        } catch (err) { toast.error(apiError(err, 'Could not rename')); } finally { setBusy(null); }
    };
    const remove = async (d) => {
        if (!window.confirm(`Remove ${d.preferred_name} from My Drivers?`)) return;
        setBusy(d.id);
        try { await axios.delete(`${API}/my-drivers/${d.id}`); setDrivers((list) => list.filter((x) => x.id !== d.id)); }
        catch (err) { toast.error(apiError(err, 'Could not remove')); } finally { setBusy(null); }
    };

    return (
        <DashboardLayout>
            <div className="max-w-4xl mx-auto space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl sm:text-3xl flex items-center gap-2"><Users className="w-7 h-7 text-primary" />My Drivers</h1>
                    <p className="text-muted-foreground text-sm mt-1">Drivers you saved after a delivery. Send them requests for now or later — on their own or together with all drivers.</p>
                </div>
                {!drivers ? (
                    <div className="flex justify-center py-16"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                ) : drivers.length === 0 ? (
                    <Card className="rounded-sm"><CardContent className="py-12 text-center space-y-2">
                        <Users className="w-12 h-12 mx-auto text-muted-foreground/50" />
                        <h3 className="font-heading font-bold text-lg">No saved drivers yet</h3>
                        <p className="text-sm text-muted-foreground max-w-md mx-auto">After a delivery, rate the driver and add them here with a name you'll recognise.</p>
                    </CardContent></Card>
                ) : (
                    <div className="grid sm:grid-cols-2 gap-4">
                        {drivers.map((d) => (
                            <Card key={d.id} className="rounded-sm" data-testid="saved-driver-card">
                                <CardContent className="p-5 space-y-3">
                                    <div className="flex items-start justify-between gap-2">
                                        {editing === d.id ? (
                                            <div className="flex items-center gap-1.5 flex-1">
                                                <Input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} className="h-8 rounded-sm" />
                                                <Button size="icon" variant="ghost" className="h-8 w-8 text-emerald-600" disabled={busy === d.id} onClick={() => rename(d)}><Check className="w-4 h-4" /></Button>
                                                <Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => setEditing(null)}><X className="w-4 h-4" /></Button>
                                            </div>
                                        ) : (
                                            <>
                                                <div className="min-w-0">
                                                    <div className="flex items-center gap-2 flex-wrap">
                                                        <span className="font-heading font-bold text-lg truncate">{d.preferred_name}</span>
                                                        <Badge className={AVAIL[d.availability] || AVAIL.offline} data-testid="driver-availability">
                                                            {d.availability === 'available' && <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse mr-1.5" />}
                                                            {d.availability_label || 'Offline'}
                                                        </Badge>
                                                    </div>
                                                    <p className="text-xs text-muted-foreground">
                                                        {d.full_name}{d.availability !== 'available' && d.last_seen ? ` · last seen ${ago(d.last_seen)}` : ''}
                                                    </p>
                                                </div>
                                                <div className="flex">
                                                    <Button size="icon" variant="ghost" className="h-8 w-8" title="Rename" onClick={() => { setEditing(d.id); setName(d.preferred_name); }}><Pencil className="w-3.5 h-3.5" /></Button>
                                                    <Button size="icon" variant="ghost" className="h-8 w-8 text-red-600" title="Remove" disabled={busy === d.id} onClick={() => remove(d)}><Trash2 className="w-3.5 h-3.5" /></Button>
                                                </div>
                                            </>
                                        )}
                                    </div>
                                    <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
                                        <span className="inline-flex items-center gap-1"><Star className="w-3.5 h-3.5 fill-yellow-400 text-yellow-400" />{d.rating ? Number(d.rating).toFixed(1) : 'New'} · {d.total_trips} trips</span>
                                        {d.city && <span className="inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5" />{d.city}</span>}
                                        {d.vehicle?.type && <span className="inline-flex items-center gap-1 capitalize"><Truck className="w-3.5 h-3.5" />{[d.vehicle.color, d.vehicle.make, d.vehicle.model].filter(Boolean).join(' ') || d.vehicle.type}</span>}
                                    </div>
                                    <Button size="sm" className="w-full rounded-sm" onClick={() => navigate(`/orders/new?driver=${d.driver_id}`)} data-testid="send-to-saved-driver">
                                        <Send className="w-3.5 h-3.5 mr-1.5" />Send a delivery request
                                    </Button>
                                </CardContent>
                            </Card>
                        ))}
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
