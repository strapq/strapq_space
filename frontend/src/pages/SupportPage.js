import { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { toast } from 'sonner';
import { LifeBuoy, Loader2, Plus, Send, ArrowLeft, CheckCircle2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const STATUS = {
    open: ['Open', 'bg-blue-100 text-blue-800'],
    in_progress: ['Being worked on', 'bg-amber-100 text-amber-800'],
    waiting_on_user: ['Needs your reply', 'bg-violet-100 text-violet-800'],
    resolved: ['Resolved', 'bg-emerald-100 text-emerald-800'],
    closed: ['Closed', 'bg-slate-100 text-slate-700'],
};
const errorText = (e, f) => {
    const d = e.response?.data?.detail;
    return typeof d === 'string' ? d : Array.isArray(d) ? (d[0]?.msg || f) : f;
};

/** Help & support: report a problem, follow the conversation with strapQ, close it when fixed. */
export default function SupportPage() {
    const [params, setParams] = useSearchParams();
    const [issues, setIssues] = useState([]);
    const [categories, setCategories] = useState([]);
    const [loading, setLoading] = useState(true);
    const [detail, setDetail] = useState(null);
    const [reply, setReply] = useState('');
    const [busy, setBusy] = useState(false);
    const orderId = params.get('order');
    const [creating, setCreating] = useState(!!orderId);
    const [form, setForm] = useState({ category: orderId ? 'delivery' : 'other', subject: '', description: '' });
    const issueId = params.get('issue');

    const load = useCallback(async () => {
        try {
            const [i, c] = await Promise.all([axios.get(`${API}/support/issues`), axios.get(`${API}/support/categories`)]);
            setIssues(i.data.issues || []);
            setCategories(c.data.categories || []);
        } catch (e) {
            toast.error('Could not load your issues');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);
    useEffect(() => {
        if (!issueId) { setDetail(null); return; }
        axios.get(`${API}/support/issues/${issueId}`).then((r) => setDetail(r.data)).catch(() => toast.error('Issue not found'));
    }, [issueId]);

    const create = async (ev) => {
        ev.preventDefault();
        setBusy(true);
        try {
            const res = await axios.post(`${API}/support/issues`, { ...form, order_id: orderId || null });
            toast.success(`Reported — reference ${res.data.reference}`);
            setCreating(false);
            setForm({ category: 'other', subject: '', description: '' });
            setParams({ issue: res.data.id });
            load();
        } catch (e) {
            toast.error(errorText(e, 'Could not send your report'));
        } finally {
            setBusy(false);
        }
    };

    const send = async () => {
        if (!reply.trim()) return;
        setBusy(true);
        try {
            const res = await axios.post(`${API}/support/issues/${detail.id}/messages`, { body: reply.trim() });
            setDetail(res.data);
            setReply('');
            load();
        } catch (e) {
            toast.error(errorText(e, 'Could not send'));
        } finally {
            setBusy(false);
        }
    };

    const close = async () => {
        setBusy(true);
        try {
            const res = await axios.post(`${API}/support/issues/${detail.id}/close`);
            setDetail({ ...detail, ...res.data });
            load();
        } finally {
            setBusy(false);
        }
    };

    return (
        <DashboardLayout>
            <div className="max-w-3xl mx-auto space-y-6">
                <div className="flex items-start justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl flex items-center gap-2"><LifeBuoy className="w-6 h-6 text-primary" /> Help & support</h1>
                        <p className="text-sm text-muted-foreground mt-1">Report a problem with a delivery, payment or your account. The strapQ team replies here and by email.</p>
                    </div>
                    {!creating && !detail && (
                        <Button onClick={() => setCreating(true)} data-testid="new-issue-btn"><Plus className="w-4 h-4 mr-1" /> Report a problem</Button>
                    )}
                </div>

                {creating && (
                    <Card>
                        <CardHeader className="pb-2"><CardTitle className="text-base">What went wrong?</CardTitle></CardHeader>
                        <CardContent>
                            <form onSubmit={create} className="space-y-4">
                                {orderId && <p className="text-xs text-muted-foreground">About order <code>{orderId.slice(0, 8)}…</code></p>}
                                <div className="space-y-1.5">
                                    <Label>Topic</Label>
                                    <div className="flex flex-wrap gap-2">
                                        {categories.map((c) => (
                                            <Button key={c.value} type="button" size="sm" variant={form.category === c.value ? 'default' : 'outline'}
                                                onClick={() => setForm({ ...form, category: c.value })}>{c.label}</Button>
                                        ))}
                                    </div>
                                </div>
                                <div className="space-y-1.5">
                                    <Label htmlFor="subject">Short summary</Label>
                                    <Input id="subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} minLength={4} maxLength={200} required placeholder="e.g. Rider didn't arrive" />
                                </div>
                                <div className="space-y-1.5">
                                    <Label htmlFor="desc">Details</Label>
                                    <Textarea id="desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} minLength={10} maxLength={5000} required className="min-h-[120px]" placeholder="What happened, when, and what you expected" />
                                </div>
                                <div className="flex gap-2 justify-end">
                                    <Button type="button" variant="ghost" onClick={() => { setCreating(false); setParams({}); }}>Cancel</Button>
                                    <Button type="submit" disabled={busy}>{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Send report'}</Button>
                                </div>
                            </form>
                        </CardContent>
                    </Card>
                )}

                {detail ? (
                    <Card>
                        <CardHeader className="pb-2">
                            <Button variant="ghost" size="sm" className="w-fit -ml-2" onClick={() => setParams({})}><ArrowLeft className="w-4 h-4 mr-1" /> My issues</Button>
                            <CardTitle className="text-base flex items-center gap-2 flex-wrap">
                                <code className="text-xs bg-muted px-1.5 py-0.5 rounded">{detail.reference}</code> {detail.subject}
                                <Badge className={`${STATUS[detail.status]?.[1]} hover:bg-inherit`}>{STATUS[detail.status]?.[0]}</Badge>
                            </CardTitle>
                        </CardHeader>
                        <CardContent className="space-y-4">
                            <p className="text-sm whitespace-pre-wrap">{detail.description}</p>
                            <div className="space-y-3 border-t pt-4" data-testid="support-thread">
                                {(detail.messages || []).map((m) => (
                                    <div key={m.id} className={`rounded-lg p-3 text-sm ${m.from_admin ? 'bg-primary/5 mr-8' : 'bg-muted ml-8'}`}>
                                        <div className="text-xs text-muted-foreground mb-1">{m.from_admin ? 'strapQ support' : 'You'} · {new Date(m.created_at).toLocaleString()}</div>
                                        <p className="whitespace-pre-wrap">{m.body}</p>
                                    </div>
                                ))}
                                {(detail.messages || []).length === 0 && <p className="text-sm text-muted-foreground">We'll reply here soon.</p>}
                            </div>
                            {detail.resolution && ['resolved', 'closed'].includes(detail.status) && (
                                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm">
                                    <p className="font-medium text-emerald-800 flex items-center gap-1"><CheckCircle2 className="w-4 h-4" /> Resolution</p>
                                    <p className="text-emerald-900 mt-1 whitespace-pre-wrap">{detail.resolution}</p>
                                </div>
                            )}
                            {detail.status !== 'closed' ? (
                                <div className="space-y-2">
                                    <Textarea value={reply} onChange={(e) => setReply(e.target.value)} placeholder={detail.status === 'resolved' ? 'Still a problem? Reply to reopen…' : 'Add a reply…'} className="min-h-[80px]" />
                                    <div className="flex justify-between">
                                        <Button variant="ghost" size="sm" onClick={close} disabled={busy}>It's sorted — close</Button>
                                        <Button size="sm" onClick={send} disabled={busy || !reply.trim()}>
                                            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4 mr-1" />} Send
                                        </Button>
                                    </div>
                                </div>
                            ) : <p className="text-xs text-muted-foreground">This issue is closed. Report a new problem if you need more help.</p>}
                        </CardContent>
                    </Card>
                ) : !creating && (
                    loading ? (
                        <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                    ) : issues.length === 0 ? (
                        <Card><CardContent className="py-12 text-center text-muted-foreground">No reported problems. If something goes wrong, tap "Report a problem".</CardContent></Card>
                    ) : (
                        <div className="space-y-2">
                            {issues.map((i) => (
                                <button key={i.id} type="button" className="w-full text-left" onClick={() => setParams({ issue: i.id })}>
                                    <Card className="hover:border-primary/40 transition">
                                        <CardContent className="py-3 flex items-center gap-3 flex-wrap">
                                            <code className="text-xs bg-muted px-1.5 py-0.5 rounded">{i.reference}</code>
                                            <span className="text-sm font-medium flex-1 truncate">{i.subject}</span>
                                            <Badge className={`${STATUS[i.status]?.[1]} hover:bg-inherit`}>{STATUS[i.status]?.[0]}</Badge>
                                            <span className="text-xs text-muted-foreground">{new Date(i.last_activity_at).toLocaleDateString()}</span>
                                        </CardContent>
                                    </Card>
                                </button>
                            ))}
                        </div>
                    )
                )}
            </div>
        </DashboardLayout>
    );
}

