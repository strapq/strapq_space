import { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { toast } from 'sonner';
import { LifeBuoy, Loader2, Send, Lock, UserCheck, Search, ArrowLeft } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const STATUS_TONE = {
    open: 'bg-blue-100 text-blue-800', in_progress: 'bg-amber-100 text-amber-800',
    waiting_on_user: 'bg-violet-100 text-violet-800', resolved: 'bg-emerald-100 text-emerald-800',
    closed: 'bg-slate-100 text-slate-700',
};
const PRIORITY_TONE = { low: 'text-slate-500', normal: 'text-slate-700', high: 'text-orange-600', urgent: 'text-red-600 font-semibold' };
const label = (s) => (s || '').replace(/_/g, ' ');
const errorText = (e, f) => (typeof e.response?.data?.detail === 'string' ? e.response.data.detail : f);

export default function AdminIssuesPage() {
    const [params, setParams] = useSearchParams();
    const [issues, setIssues] = useState([]);
    const [counts, setCounts] = useState({});
    const [status, setStatus] = useState('active');
    const [assigned, setAssigned] = useState('');
    const [q, setQ] = useState('');
    const [loading, setLoading] = useState(true);
    const [detail, setDetail] = useState(null);
    const [reply, setReply] = useState('');
    const [internal, setInternal] = useState(false);
    const [resolution, setResolution] = useState('');
    const [saving, setSaving] = useState(false);
    const selectedId = params.get('id');

    const load = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/admin/issues`, { params: { status: status || undefined, assigned: assigned || undefined, q: q || undefined } });
            setIssues(res.data.issues || []);
            setCounts(res.data.counts || {});
        } catch (e) {
            toast.error(errorText(e, 'Could not load issues'));
        } finally {
            setLoading(false);
        }
    }, [status, assigned, q]);

    const loadDetail = useCallback(async (id) => {
        try {
            const res = await axios.get(`${API}/admin/issues/${id}`);
            setDetail(res.data);
            setResolution(res.data.resolution || '');
        } catch (e) {
            toast.error(errorText(e, 'Could not open the issue'));
        }
    }, []);

    useEffect(() => { load(); }, [load]);
    useEffect(() => { if (selectedId) loadDetail(selectedId); else setDetail(null); }, [selectedId, loadDetail]);

    const update = async (patch) => {
        setSaving(true);
        try {
            const res = await axios.patch(`${API}/admin/issues/${detail.id}`, patch);
            setDetail(res.data);
            toast.success('Updated');
            load();
        } catch (e) {
            toast.error(errorText(e, 'Update failed'));
        } finally {
            setSaving(false);
        }
    };

    const send = async () => {
        if (!reply.trim()) return;
        setSaving(true);
        try {
            const res = await axios.post(`${API}/admin/issues/${detail.id}/messages`, { body: reply.trim(), internal });
            setDetail(res.data);
            setReply('');
            load();
        } catch (e) {
            toast.error(errorText(e, 'Could not send'));
        } finally {
            setSaving(false);
        }
    };

    return (
        <AdminLayout>
            <div className="space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl flex items-center gap-2"><LifeBuoy className="w-6 h-6 text-primary" /> Issue desk</h1>
                    <p className="text-sm text-muted-foreground mt-1">Problems reported by users. Assign, reply, resolve — every action is logged.</p>
                </div>

                {detail ? (
                    <div className="grid lg:grid-cols-3 gap-6">
                        <div className="lg:col-span-2 space-y-4">
                            <Button variant="ghost" size="sm" onClick={() => setParams({})}><ArrowLeft className="w-4 h-4 mr-1" /> All issues</Button>
                            <Card>
                                <CardHeader className="pb-2">
                                    <CardTitle className="text-base flex items-center gap-2 flex-wrap">
                                        <code className="text-xs bg-muted px-1.5 py-0.5 rounded">{detail.reference}</code>
                                        {detail.subject}
                                        <Badge className={`${STATUS_TONE[detail.status]} hover:bg-inherit`}>{label(detail.status)}</Badge>
                                    </CardTitle>
                                    <p className="text-xs text-muted-foreground">{detail.category_label} · opened {new Date(detail.created_at).toLocaleString()}</p>
                                </CardHeader>
                                <CardContent className="space-y-4">
                                    <p className="text-sm whitespace-pre-wrap">{detail.description}</p>
                                    <div className="space-y-3 border-t pt-4" data-testid="issue-thread">
                                        {(detail.messages || []).map((m) => (
                                            <div key={m.id} className={`rounded-lg p-3 text-sm ${m.internal ? 'bg-yellow-50 border border-yellow-200' : m.from_admin ? 'bg-primary/5 ml-8' : 'bg-muted mr-8'}`}>
                                                <div className="text-xs text-muted-foreground mb-1 flex items-center gap-1">
                                                    {m.internal && <Lock className="w-3 h-3" />}
                                                    {m.internal ? 'Internal note' : m.from_admin ? 'strapQ support' : (detail.reporter?.name || 'User')} · {new Date(m.created_at).toLocaleString()}
                                                </div>
                                                <p className="whitespace-pre-wrap">{m.body}</p>
                                            </div>
                                        ))}
                                        {(detail.messages || []).length === 0 && <p className="text-sm text-muted-foreground">No replies yet.</p>}
                                    </div>
                                    {detail.status !== 'closed' && (
                                        <div className="space-y-2">
                                            <Textarea value={reply} onChange={(e) => setReply(e.target.value)} placeholder={internal ? 'Internal note (the user never sees this)…' : 'Reply to the user…'} className="min-h-[80px]" />
                                            <div className="flex items-center justify-between">
                                                <label className="text-xs flex items-center gap-2 cursor-pointer">
                                                    <input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} /> Internal note
                                                </label>
                                                <Button size="sm" onClick={send} disabled={saving || !reply.trim()}>
                                                    {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4 mr-1" />} {internal ? 'Add note' : 'Send reply'}
                                                </Button>
                                            </div>
                                        </div>
                                    )}
                                </CardContent>
                            </Card>
                        </div>

                        <div className="space-y-4">
                            <Card>
                                <CardHeader className="pb-2"><CardTitle className="text-sm">Reporter</CardTitle></CardHeader>
                                <CardContent className="text-sm space-y-1">
                                    <p className="font-medium">{detail.reporter?.name} {detail.reporter?.business_name ? `· ${detail.reporter.business_name}` : ''}</p>
                                    <p className="text-muted-foreground">{detail.reporter?.email}</p>
                                    <p className="text-muted-foreground">{detail.reporter?.phone}</p>
                                    <p className="text-xs">Role: {detail.reporter?.role} · KYC: {label(detail.reporter?.verification_status)}</p>
                                    {detail.order && (
                                        <p className="text-xs pt-2">Order <code>{detail.order.tracking_code}</code> — {label(detail.order.status)}</p>
                                    )}
                                </CardContent>
                            </Card>
                            <Card>
                                <CardHeader className="pb-2"><CardTitle className="text-sm">Handle</CardTitle></CardHeader>
                                <CardContent className="space-y-3 text-sm">
                                    <div>
                                        <p className="text-xs text-muted-foreground mb-1">Assigned to</p>
                                        <div className="flex items-center gap-2">
                                            <span className="flex-1">{detail.assigned_to?.name || 'Unassigned'}</span>
                                            <Button size="sm" variant="outline" onClick={() => update({ assigned_to: 'me' })} disabled={saving}><UserCheck className="w-3.5 h-3.5 mr-1" /> Me</Button>
                                        </div>
                                    </div>
                                    <div>
                                        <p className="text-xs text-muted-foreground mb-1">Priority</p>
                                        <div className="flex gap-1 flex-wrap">
                                            {['low', 'normal', 'high', 'urgent'].map((p) => (
                                                <Button key={p} size="sm" variant={detail.priority === p ? 'default' : 'outline'} onClick={() => update({ priority: p })} disabled={saving}>{p}</Button>
                                            ))}
                                        </div>
                                    </div>
                                    <div>
                                        <p className="text-xs text-muted-foreground mb-1">Status</p>
                                        <div className="flex gap-1 flex-wrap">
                                            {['in_progress', 'waiting_on_user'].map((s) => (
                                                <Button key={s} size="sm" variant={detail.status === s ? 'default' : 'outline'} onClick={() => update({ status: s })} disabled={saving}>{label(s)}</Button>
                                            ))}
                                        </div>
                                    </div>
                                    <div className="space-y-2">
                                        <p className="text-xs text-muted-foreground">Resolution (shown to the user)</p>
                                        <Textarea value={resolution} onChange={(e) => setResolution(e.target.value)} className="min-h-[70px]" placeholder="What was done to fix it" />
                                        <div className="flex gap-2">
                                            <Button size="sm" className="bg-emerald-600 hover:bg-emerald-700 text-white" disabled={saving || !resolution.trim()}
                                                onClick={() => update({ resolution, status: 'resolved' })} data-testid="issue-resolve">Resolve</Button>
                                            <Button size="sm" variant="outline" disabled={saving || !resolution.trim()} onClick={() => update({ resolution, status: 'closed' })}>Close</Button>
                                            {['resolved', 'closed'].includes(detail.status) && (
                                                <Button size="sm" variant="ghost" disabled={saving} onClick={() => update({ status: 'open' })}>Reopen</Button>
                                            )}
                                        </div>
                                    </div>
                                </CardContent>
                            </Card>
                        </div>
                    </div>
                ) : (
                    <>
                        <div className="flex flex-wrap gap-2 items-center">
                            {[['active', 'Active'], ['open', 'Open'], ['in_progress', 'In progress'], ['waiting_on_user', 'Waiting on user'], ['resolved', 'Resolved'], ['closed', 'Closed'], ['', 'All']].map(([v, l]) => (
                                <Button key={v || 'all'} size="sm" variant={status === v ? 'default' : 'outline'} onClick={() => setStatus(v)}>
                                    {l}{counts[v] ? ` (${counts[v]})` : ''}
                                </Button>
                            ))}
                            <span className="mx-2 text-muted-foreground">|</span>
                            {[['', 'Everyone'], ['me', 'Mine'], ['unassigned', 'Unassigned']].map(([v, l]) => (
                                <Button key={v || 'everyone'} size="sm" variant={assigned === v ? 'secondary' : 'ghost'} onClick={() => setAssigned(v)}>{l}</Button>
                            ))}
                            <div className="relative ml-auto">
                                <Search className="w-4 h-4 absolute left-2 top-1/2 -translate-y-1/2 text-muted-foreground" />
                                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="ISS-… or subject" className="pl-8 h-9 w-56" />
                            </div>
                        </div>
                        {loading ? (
                            <div className="flex justify-center py-16"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                        ) : issues.length === 0 ? (
                            <Card><CardContent className="py-12 text-center text-muted-foreground">No issues here 🎉</CardContent></Card>
                        ) : (
                            <div className="space-y-2">
                                {issues.map((i) => (
                                    <button key={i.id} type="button" onClick={() => setParams({ id: i.id })} className="w-full text-left" data-testid="issue-row">
                                        <Card className="hover:border-primary/40 transition">
                                            <CardContent className="py-3 flex items-center gap-3 flex-wrap">
                                                <code className="text-xs bg-muted px-1.5 py-0.5 rounded">{i.reference}</code>
                                                <span className="font-medium text-sm flex-1 min-w-[12rem] truncate">{i.subject}</span>
                                                <span className="text-xs text-muted-foreground">{i.category_label}</span>
                                                <span className={`text-xs ${PRIORITY_TONE[i.priority]}`}>{i.priority}</span>
                                                <Badge className={`${STATUS_TONE[i.status]} hover:bg-inherit`}>{label(i.status)}</Badge>
                                                <span className="text-xs text-muted-foreground w-32 truncate">{i.assigned_to?.name || 'Unassigned'}</span>
                                                <span className="text-xs text-muted-foreground">{new Date(i.last_activity_at).toLocaleString()}</span>
                                            </CardContent>
                                        </Card>
                                    </button>
                                ))}
                            </div>
                        )}
                    </>
                )}
            </div>
        </AdminLayout>
    );
}

