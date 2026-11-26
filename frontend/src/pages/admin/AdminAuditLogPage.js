import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { toast } from 'sonner';
import { History, Loader2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const GROUPS = [['', 'All'], ['kyc.', 'Verification'], ['listing.', 'Storage listings'], ['issue.', 'Issues'], ['admin.', 'Admin team'], ['order.', 'Orders']];
const PAGE = 50;

export default function AdminAuditLogPage() {
    const [entries, setEntries] = useState([]);
    const [total, setTotal] = useState(0);
    const [group, setGroup] = useState('');
    const [target, setTarget] = useState('');
    const [offset, setOffset] = useState(0);
    const [loading, setLoading] = useState(true);

    const load = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/admin/audit-log`, {
                params: { action: group || undefined, target_id: target.trim() || undefined, limit: PAGE, offset },
            });
            setEntries(res.data.entries || []);
            setTotal(res.data.total || 0);
        } catch (e) {
            toast.error('Could not load the activity log');
        } finally {
            setLoading(false);
        }
    }, [group, target, offset]);

    useEffect(() => { load(); }, [load]);

    return (
        <AdminLayout>
            <div className="space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl flex items-center gap-2"><History className="w-6 h-6 text-primary" /> Activity log</h1>
                    <p className="text-sm text-muted-foreground mt-1">Every admin action — who viewed or decided on KYC, reviewed listings, handled issues or changed the admin team.</p>
                </div>
                <div className="flex flex-wrap gap-2 items-center">
                    {GROUPS.map(([v, l]) => (
                        <Button key={v || 'all'} size="sm" variant={group === v ? 'default' : 'outline'} onClick={() => { setGroup(v); setOffset(0); }}>{l}</Button>
                    ))}
                    <Input value={target} onChange={(e) => { setTarget(e.target.value); setOffset(0); }} placeholder="Filter by user / order / issue id" className="h-9 w-72 ml-auto" />
                </div>
                <Card>
                    <CardContent className="p-0">
                        {loading ? (
                            <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                        ) : entries.length === 0 ? (
                            <p className="text-center text-muted-foreground py-12">No activity yet</p>
                        ) : (
                            <div className="divide-y">
                                {entries.map((e) => (
                                    <div key={e.id} className="px-4 py-3 text-sm flex flex-wrap gap-x-4 gap-y-1" data-testid="audit-row">
                                        <span className="text-xs text-muted-foreground w-40">{new Date(e.created_at).toLocaleString()}</span>
                                        <code className="text-xs bg-muted px-1.5 py-0.5 rounded h-fit">{e.action}</code>
                                        <span className="flex-1 min-w-[16rem]">{e.summary}</span>
                                        <span className="text-xs text-muted-foreground">{e.actor_email || 'system (CLI)'}{e.ip ? ` · ${e.ip}` : ''}</span>
                                    </div>
                                ))}
                            </div>
                        )}
                    </CardContent>
                </Card>
                {total > PAGE && (
                    <div className="flex items-center justify-between text-sm">
                        <span className="text-muted-foreground">{offset + 1}–{Math.min(offset + PAGE, total)} of {total}</span>
                        <div className="flex gap-2">
                            <Button size="sm" variant="outline" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Newer</Button>
                            <Button size="sm" variant="outline" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>Older</Button>
                        </div>
                    </div>
                )}
            </div>
        </AdminLayout>
    );
}

