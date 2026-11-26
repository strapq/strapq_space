import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { UserCog, Loader2, Crown, Trash2, UserPlus } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const errorText = (e, f) => (typeof e.response?.data?.detail === 'string' ? e.response.data.detail : f);

/** Super admin only: add / remove strapQ admins. */
export default function AdminAdminsPage() {
    const [admins, setAdmins] = useState([]);
    const [email, setEmail] = useState('');
    const [loading, setLoading] = useState(true);
    const [busy, setBusy] = useState(false);

    const load = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/admin/admins`);
            setAdmins(res.data.admins || []);
        } catch (e) {
            toast.error(errorText(e, 'Only the super admin can manage admins'));
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);

    const add = async (ev) => {
        ev.preventDefault();
        if (!email.trim()) return;
        setBusy(true);
        try {
            await axios.post(`${API}/admin/admins`, { email: email.trim() });
            toast.success(`${email.trim()} is now an admin`);
            setEmail('');
            load();
        } catch (e) {
            toast.error(errorText(e, 'Could not add admin'));
        } finally {
            setBusy(false);
        }
    };

    const remove = async (a) => {
        if (!window.confirm(`Remove admin access from ${a.email}?`)) return;
        setBusy(true);
        try {
            await axios.delete(`${API}/admin/admins/${a.id}`);
            toast.success('Admin removed');
            load();
        } catch (e) {
            toast.error(errorText(e, 'Could not remove admin'));
        } finally {
            setBusy(false);
        }
    };

    return (
        <AdminLayout>
            <div className="space-y-6 max-w-3xl">
                <div>
                    <h1 className="font-heading font-bold text-2xl flex items-center gap-2"><UserCog className="w-6 h-6 text-primary" /> Admin team</h1>
                    <p className="text-sm text-muted-foreground mt-1">Only the super admin can add or remove admins. The person must already have a strapQ account.</p>
                </div>
                <Card>
                    <CardHeader className="pb-2"><CardTitle className="text-base">Add an admin</CardTitle></CardHeader>
                    <CardContent>
                        <form onSubmit={add} className="flex gap-2">
                            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="their account email" required />
                            <Button type="submit" disabled={busy}>{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <UserPlus className="w-4 h-4 mr-1" />} Add</Button>
                        </form>
                    </CardContent>
                </Card>
                <Card>
                    <CardContent className="p-0">
                        {loading ? (
                            <div className="flex justify-center py-10"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                        ) : (
                            <div className="divide-y">
                                {admins.map((a) => (
                                    <div key={a.id} className="px-4 py-3 flex items-center gap-3" data-testid="admin-row">
                                        <div className="flex-1">
                                            <p className="text-sm font-medium flex items-center gap-2">
                                                {a.full_name}
                                                {a.is_super_admin && <Badge className="bg-amber-100 text-amber-800 hover:bg-amber-100"><Crown className="w-3 h-3 mr-1" /> Super admin</Badge>}
                                            </p>
                                            <p className="text-xs text-muted-foreground">{a.email}</p>
                                        </div>
                                        {!a.is_super_admin && (
                                            <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(a)} disabled={busy}>
                                                <Trash2 className="w-4 h-4 mr-1" /> Remove
                                            </Button>
                                        )}
                                    </div>
                                ))}
                            </div>
                        )}
                    </CardContent>
                </Card>
            </div>
        </AdminLayout>
    );
}

