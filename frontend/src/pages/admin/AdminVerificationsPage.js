import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Checkbox } from '@/components/ui/checkbox';
import { toast } from 'sonner';
import {
    ShieldCheck, CheckCircle2, XCircle, AlertCircle, Loader2, Eye, Camera, Upload, FileText, User,
    ChevronDown, ChevronUp, Ban,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const FILTERS = [
    { value: 'under_review', label: 'Pending review' },
    { value: 'changes_requested', label: 'Changes requested' },
    { value: 'verified', label: 'Approved' },
    { value: 'rejected', label: 'Rejected' },
    { value: 'suspended', label: 'Suspended' },
    { value: 'all', label: 'All' },
];

const errorText = (error, fallback) => {
    const d = error.response?.data?.detail;
    if (typeof d === 'string') return d;
    return d?.message || fallback;
};

function CaptureBadge({ capture, rule }) {
    if (!capture) return null;
    const bad = rule === 'camera' && capture !== 'camera';
    return (
        <Badge className={`text-[10px] px-1.5 py-0 ${bad ? 'bg-red-100 text-red-700' : capture === 'camera' ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-700'} hover:bg-inherit`}>
            {capture === 'camera' ? <Camera className="w-3 h-3 mr-1" /> : <Upload className="w-3 h-3 mr-1" />}
            {capture === 'camera' ? 'Live camera' : 'Uploaded'}{bad ? ' — not allowed' : ''}
        </Badge>
    );
}

function FieldTile({ f, canFlag, flaggedNote, onToggleFlag, onNoteChange }) {
    const isFlagged = flaggedNote !== undefined;
    const flagBar = (
        <div className="px-3 pb-2.5 pt-1 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
                {f.previously_approved && !isFlagged && (
                    <span className="text-[10px] font-medium text-emerald-700 bg-emerald-100 px-1.5 py-0.5 rounded">Checked ✓</span>
                )}
                {canFlag && (
                    <button
                        type="button"
                        onClick={() => onToggleFlag(f.key)}
                        className={`text-[11px] font-medium px-2 py-0.5 rounded border ml-auto ${isFlagged ? 'bg-amber-100 border-amber-400 text-amber-900' : 'bg-background border-border text-muted-foreground hover:text-amber-700 hover:border-amber-300'}`}
                    >
                        {isFlagged ? 'Flagged to fix ✕' : 'Flag to fix'}
                    </button>
                )}
            </div>
            {isFlagged && (
                <input
                    type="text"
                    value={flaggedNote}
                    onChange={(e) => onNoteChange(f.key, e.target.value)}
                    placeholder="What should the user fix? (e.g. blurry photo)"
                    className="w-full text-xs px-2 py-1.5 rounded border border-amber-300 bg-white focus:outline-none focus:ring-1 focus:ring-amber-400"
                />
            )}
        </div>
    );
    if (f.url !== undefined) {
        return (
            <div className={`rounded-lg border overflow-hidden ${isFlagged ? 'border-amber-400 bg-amber-50/40' : 'bg-muted/30'}`}>
                <div className="px-3 pt-2 flex items-center justify-between gap-2">
                    <p className="text-xs text-muted-foreground">{f.label}{f.required ? '' : ' (optional)'}</p>
                    <CaptureBadge capture={f.capture} rule={f.capture_rule} />
                </div>
                {f.url ? (
                    f.is_pdf ? (
                        <a href={f.url} target="_blank" rel="noreferrer" className="m-3 flex items-center gap-1 text-primary text-sm hover:underline">
                            <FileText className="w-4 h-4" /> Open PDF
                        </a>
                    ) : (
                        <a href={f.url} target="_blank" rel="noreferrer" title="Open full size">
                            <img src={f.url} alt={f.label} className="w-full h-40 object-contain bg-white mt-2" />
                        </a>
                    )
                ) : (
                    <p className={`text-sm px-3 pb-3 pt-1 ${f.required ? 'text-red-600' : 'text-muted-foreground'}`}>Not provided</p>
                )}
                {(canFlag || f.previously_approved) && flagBar}
            </div>
        );
    }
    return (
        <div className={`rounded-lg border ${isFlagged ? 'border-amber-400 bg-amber-50/40' : 'bg-muted/50 border-transparent'}`}>
            <div className="p-3 pb-2">
                <p className="text-xs text-muted-foreground">{f.label}</p>
                <p className={`text-sm mt-0.5 ${['nin', 'bvn', 'licence', 'cac_number'].includes(f.kind) ? 'font-mono' : 'font-medium'} ${f.value ? '' : 'text-red-600'}`}>
                    {f.value || (f.required ? 'Missing' : '—')}
                </p>
            </div>
            {(canFlag || f.previously_approved) && flagBar}
        </div>
    );
}

export default function AdminVerificationsPage() {
    const [verifications, setVerifications] = useState([]);
    const [loading, setLoading] = useState(true);
    const [filter, setFilter] = useState('under_review');
    const [expandedId, setExpandedId] = useState(null);
    const [reason, setReason] = useState('');
    const [ticks, setTicks] = useState({});
    const [flags, setFlags] = useState({}); // { [fieldKey]: "note for user" }
    const [actionLoading, setActionLoading] = useState(null);

    const fetchVerifications = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/admin/verifications`, { params: { status_filter: filter } });
            setVerifications(res.data.verifications || []);
        } catch (error) {
            toast.error(errorText(error, 'Could not load the queue'));
        } finally {
            setLoading(false);
        }
    }, [filter]);

    useEffect(() => { fetchVerifications(); }, [fetchVerifications]);

    const open = (id) => {
        setExpandedId(expandedId === id ? null : id);
        setTicks({});
        setFlags({});
        setReason('');
    };

    const toggleFlag = (key) => {
        setFlags((prev) => {
            if (prev[key] !== undefined) {
                const next = { ...prev };
                delete next[key];
                return next;
            }
            return { ...prev, [key]: '' };
        });
    };

    const setFlagNote = (key, note) => setFlags((prev) => ({ ...prev, [key]: note }));

    const act = async (v, action) => {
        const flaggedCount = Object.keys(flags).length;
        if (action !== 'approve' && !reason.trim() && !(action === 'request_changes' && flaggedCount > 0)) {
            toast.error('Write a reason or flag at least one item to fix');
            return;
        }
        if (action === 'suspend' && !window.confirm(`Suspend ${v.full_name}? They will lose verified access.`)) return;
        setActionLoading(v.id);
        try {
            await axios.post(`${API}/admin/verifications/${v.id}/review`, {
                action,
                reject_reason: action === 'approve' ? null : (reason.trim() || null),
                checklist: action === 'approve' ? ticks : null,
                flagged_fields: action === 'request_changes' && flaggedCount > 0 ? flags : null,
            });
            toast.success({ approve: 'Approved', reject: 'Rejected', request_changes: 'Changes requested', suspend: 'Suspended' }[action]);
            setExpandedId(null);
            fetchVerifications();
        } catch (error) {
            toast.error(errorText(error, 'Action failed'));
        } finally {
            setActionLoading(null);
        }
    };

    return (
        <AdminLayout>
            <div className="space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl text-foreground flex items-center gap-2">
                        <ShieldCheck className="w-6 h-6 text-primary" /> Verification queue
                    </h1>
                    <p className="text-muted-foreground text-sm mt-1">
                        Compare every document with what the user typed. You can't approve until each check is ticked, and you can't review your own account. Every view is logged.
                    </p>
                </div>

                <div className="flex gap-2 flex-wrap">
                    {FILTERS.map((f) => (
                        <Button key={f.value} variant={filter === f.value ? 'default' : 'outline'} size="sm" onClick={() => setFilter(f.value)}>
                            {f.label}
                            {filter === f.value && verifications.length > 0 && (
                                <Badge className="ml-2 bg-white text-primary text-[10px] px-1.5 py-0">{verifications.length}</Badge>
                            )}
                        </Button>
                    ))}
                </div>

                {loading ? (
                    <div className="flex items-center justify-center py-16"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                ) : verifications.length === 0 ? (
                    <Card><CardContent className="py-12 text-center">
                        <ShieldCheck className="w-12 h-12 text-emerald-300 mx-auto mb-3" />
                        <p className="text-muted-foreground">Nothing in this queue</p>
                    </CardContent></Card>
                ) : (
                    <div className="space-y-4">
                        {verifications.map((v) => {
                            const isOpen = expandedId === v.id;
                            const fields = v.fields || [];
                            const checks = v.checklist || [];
                            const allTicked = checks.every((c) => ticks[c.key]);
                            const busy = actionLoading === v.id;
                            return (
                                <Card key={v.id} className={isOpen ? 'border-primary/30 shadow-md' : ''} data-testid="kyc-card">
                                    <CardContent className="pt-5">
                                        <div className="flex items-center justify-between gap-3">
                                            <div className="flex items-center gap-3 min-w-0">
                                                <div className="w-10 h-10 bg-primary/10 rounded-full flex items-center justify-center shrink-0">
                                                    <User className="w-5 h-5 text-primary" />
                                                </div>
                                                <div className="min-w-0">
                                                    <p className="font-medium text-sm truncate">{v.full_name} {v.business_name ? `· ${v.business_name}` : ''}</p>
                                                    <p className="text-xs text-muted-foreground truncate">{v.email} · {v.phone}</p>
                                                </div>
                                                <Badge className="bg-primary/10 text-primary hover:bg-primary/10 shrink-0">{v.profile_label}</Badge>
                                                <Badge variant="outline" className="shrink-0">{v.verification_status.replace('_', ' ')}</Badge>
                                            </div>
                                            <div className="flex items-center gap-2">
                                                {v.submitted_at && <span className="text-xs text-muted-foreground hidden sm:block">{new Date(v.submitted_at).toLocaleString()}</span>}
                                                <Button variant="ghost" size="sm" onClick={() => open(v.id)} aria-label="Toggle details">
                                                    {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                                                </Button>
                                            </div>
                                        </div>

                                        {isOpen && (
                                            <div className="mt-5 pt-5 border-t space-y-5">
                                                <div className="text-xs text-muted-foreground">
                                                    Account name: <span className="font-medium text-foreground">{v.account_name}</span>
                                                    {v.reject_reason && <> · Last note to user: <span className="italic">{v.reject_reason}</span></>}
                                                </div>
                                                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                                                    {fields.filter((f) => f.url === undefined).map((f) => (
                                                        <FieldTile key={f.key} f={f} canFlag={v.verification_status === 'under_review'} flaggedNote={flags[f.key]} onToggleFlag={toggleFlag} onNoteChange={setFlagNote} />
                                                    ))}
                                                </div>
                                                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                                                    {fields.filter((f) => f.url !== undefined).map((f) => (
                                                        <FieldTile key={f.key} f={f} canFlag={v.verification_status === 'under_review'} flaggedNote={flags[f.key]} onToggleFlag={toggleFlag} onNoteChange={setFlagNote} />
                                                    ))}
                                                </div>

                                                {v.verification_status === 'under_review' && (
                                                    <div className="rounded-lg border p-4 space-y-2 bg-emerald-50/40">
                                                        <p className="text-sm font-medium flex items-center gap-2"><Eye className="w-4 h-4" /> Before approving, confirm:</p>
                                                        {checks.map((c) => (
                                                            <label key={c.key} className="flex items-start gap-2 text-sm cursor-pointer">
                                                                <Checkbox checked={!!ticks[c.key]} onCheckedChange={(val) => setTicks((t) => ({ ...t, [c.key]: !!val }))} data-testid={`check-${c.key}`} />
                                                                <span>{c.label}</span>
                                                            </label>
                                                        ))}
                                                    </div>
                                                )}

                                                {v.approved_checklist && (
                                                    <p className="text-xs text-emerald-700">Approved {v.approved_checklist._at ? new Date(v.approved_checklist._at).toLocaleString() : ''} with all checks confirmed.</p>
                                                )}

                                                <div className="space-y-3">
                                                    <Textarea
                                                        placeholder="Message to the user (required to reject, request changes or suspend)…"
                                                        value={reason}
                                                        onChange={(e) => setReason(e.target.value)}
                                                        className="min-h-[60px]"
                                                    />
                                                    <div className="flex flex-wrap gap-2">
                                                        {v.verification_status === 'under_review' && (
                                                            <>
                                                                <Button onClick={() => act(v, 'approve')} disabled={busy || !allTicked} className="bg-emerald-600 hover:bg-emerald-700 text-white" data-testid="kyc-approve">
                                                                    {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4 mr-2" />} Approve
                                                                </Button>
                                                                <Button variant="outline" onClick={() => act(v, 'request_changes')} disabled={busy} className="border-amber-300 text-amber-700 hover:bg-amber-50">
                                                                    <AlertCircle className="w-4 h-4 mr-2" />
                                                                    {Object.keys(flags).length > 0 ? `Request changes (${Object.keys(flags).length} flagged)` : 'Request changes'}
                                                                </Button>
                                                                <Button variant="outline" onClick={() => act(v, 'reject')} disabled={busy} className="border-red-300 text-red-700 hover:bg-red-50">
                                                                    <XCircle className="w-4 h-4 mr-2" /> Reject
                                                                </Button>
                                                            </>
                                                        )}
                                                        {v.verification_status !== 'suspended' && (
                                                            <Button variant="ghost" onClick={() => act(v, 'suspend')} disabled={busy} className="text-red-700">
                                                                <Ban className="w-4 h-4 mr-2" /> Suspend
                                                            </Button>
                                                        )}
                                                    </div>
                                                    {v.verification_status === 'under_review' && !allTicked && (
                                                        <p className="text-xs text-muted-foreground">Tick every check to enable Approve.</p>
                                                    )}
                                                </div>
                                            </div>
                                        )}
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
