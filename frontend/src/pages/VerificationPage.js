import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useUpload } from '@/hooks/useUpload';
import { CameraCapture } from '@/components/CameraCapture';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Progress } from '@/components/ui/progress';
import { toast } from 'sonner';
import {
    ShieldCheck, Upload, Camera, FileCheck, AlertCircle, CheckCircle2, Loader2, Clock, Info,
    Building2, Wallet, Ban,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TEXT_KINDS = ['name', 'name_part', 'nin', 'bvn', 'cac_number', 'licence'];
const FILE_KINDS = ['photo', 'document', 'selfie'];

function ProgressStepper({ steps = [] }) {
    if (!steps.length) return null;
    const dot = {
        done: 'bg-emerald-600 text-white border-emerald-600',
        current: 'bg-primary text-primary-foreground border-primary',
        action_needed: 'bg-amber-500 text-white border-amber-500',
        upcoming: 'bg-background text-muted-foreground border-border',
    };
    return (
        <Card>
            <CardContent className="pt-4 pb-4">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {steps.map((s, idx) => (
                        <div key={s.key} className="flex items-center gap-2.5">
                            <div className={`w-7 h-7 rounded-full border-2 flex items-center justify-center text-xs font-semibold shrink-0 ${dot[s.state] || dot.upcoming}`}>
                                {s.state === 'done' ? <CheckCircle2 className="w-4 h-4" /> : s.state === 'action_needed' ? <AlertCircle className="w-4 h-4" /> : idx + 1}
                            </div>
                            <div className="min-w-0">
                                <p className={`text-xs font-medium leading-tight ${s.state === 'action_needed' ? 'text-amber-700' : s.state === 'done' ? 'text-emerald-700' : 'text-foreground'}`}>
                                    {s.label}
                                </p>
                            </div>
                        </div>
                    ))}
                </div>
            </CardContent>
        </Card>
    );
}

function StateCard({ icon: Icon, tone, title, steps, children }) {
    const tones = {
        green: 'bg-emerald-100 text-emerald-600', amber: 'bg-amber-100 text-amber-600',
        red: 'bg-red-100 text-red-600', blue: 'bg-blue-100 text-blue-600',
    };
    return (
        <DashboardLayout>
            <div className="max-w-2xl mx-auto space-y-5 mt-4">
                {steps?.length > 0 && <ProgressStepper steps={steps} />}
                <Card>
                    <CardContent className="pt-8 pb-8 text-center space-y-3">
                        <div className={`w-16 h-16 rounded-full flex items-center justify-center mx-auto ${tones[tone]}`}>
                            <Icon className="w-8 h-8" />
                        </div>
                        <h2 className="font-heading font-bold text-2xl">{title}</h2>
                        {children}
                    </CardContent>
                </Card>
            </div>
        </DashboardLayout>
    );
}

export default function VerificationPage() {
    const { upload } = useUpload();
    const [status, setStatus] = useState(null);
    const [req, setReq] = useState(null);
    const [registered, setRegistered] = useState(null);
    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [formData, setFormData] = useState({});
    const [previews, setPreviews] = useState({});
    const [uploadingKey, setUploadingKey] = useState(null);
    const [uploadMode, setUploadMode] = useState({});      // key → 'camera' | 'upload' (camera_or_upload fields)
    const [editingApproved, setEditingApproved] = useState({}); // key → true when user wants to edit an already-approved item
    const [problems, setProblems] = useState([]);

    const loadRequirements = useCallback(async (reg) => {
        const params = reg === null || reg === undefined ? {} : { registered: reg };
        const { data } = await axios.get(`${API}/verification/requirements`, { params });
        setReq(data);
        if (reg === null || reg === undefined) setRegistered(data.asks_registered ? data.registered : null);
        return data;
    }, []);

    const refresh = useCallback(async () => {
        try {
            const [s] = await Promise.all([axios.get(`${API}/verification/status`), loadRequirements(null)]);
            setStatus(s.data);
        } catch (error) {
            toast.error('Could not load your verification status');
        } finally {
            setLoading(false);
        }
    }, [loadRequirements]);

    useEffect(() => { refresh(); }, [refresh]);

    const chooseRegistered = async (value) => {
        setRegistered(value);
        setProblems([]);
        try { await loadRequirements(value); } catch { toast.error('Could not load the requirements'); }
    };

    const uploadFile = async (field, file, capture) => {
        if (file.size > 10 * 1024 * 1024) { toast.error('File too large (max 10 MB)'); return; }
        setUploadingKey(field.key);
        try {
            const kind = file.type === 'application/pdf' ? 'document' : 'image';
            const res = await upload(file, kind, field.category, capture);
            setFormData((p) => ({ ...p, [field.key]: res.url }));
            setPreviews((p) => ({ ...p, [field.key]: kind === 'image' ? res.preview_url : null }));
        } catch (err) {
            toast.error(err.message || 'Upload failed — try again');
        } finally {
            setUploadingKey(null);
        }
    };

    if (loading) {
        return (
            <DashboardLayout>
                <div className="flex items-center justify-center h-64"><Loader2 className="w-6 h-6 animate-spin text-muted-foreground" /></div>
            </DashboardLayout>
        );
    }

    const vs = status?.verification_status;
    const steps = status?.steps || req?.steps || [];
    const fieldStatuses = req?.field_statuses || status?.field_statuses || {};
    const flaggedFields = req?.flagged_fields || status?.flagged_fields || {};
    const flaggedCount = Object.keys(flaggedFields).length;
    const approvedCount = (req?.approved_fields || status?.approved_fields || []).length;

    if (req && !req.required) {
        return (
            <StateCard icon={ShieldCheck} tone="blue" title="No verification needed">
                <p className="text-muted-foreground">Personal senders can send and receive packages without verification.</p>
            </StateCard>
        );
    }
    if (vs === 'verified') {
        return (
            <StateCard icon={ShieldCheck} tone="green" title="Verified" steps={steps}>
                <p className="text-muted-foreground">Your identity has been verified. You have full access.</p>
                {status?.reviewed_at && <p className="text-xs text-muted-foreground">Verified on {new Date(status.reviewed_at).toLocaleDateString()}</p>}
            </StateCard>
        );
    }
    if (vs === 'under_review') {
        const fieldsList = req?.fields || [];
        return (
            <StateCard icon={Clock} tone="amber" title="Under review" steps={steps}>
                <p className="text-muted-foreground">A strapQ admin is checking your documents. We'll notify you once it's done.</p>
                {status?.submitted_at && <p className="text-xs text-muted-foreground">Submitted on {new Date(status.submitted_at).toLocaleString()}</p>}
                {fieldsList.length > 0 && (
                    <div className="mt-4 pt-4 border-t text-left space-y-2 max-w-md mx-auto">
                        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Submitted items</p>
                        {fieldsList.map((f) => {
                            const st = fieldStatuses[f.key]?.status;
                            return (
                                <div key={f.key} className="flex items-center justify-between text-sm py-1 border-b last:border-0">
                                    <span className="truncate pr-2">{f.label}</span>
                                    {st === 'approved' ? (
                                        <span className="text-xs text-emerald-700 font-medium shrink-0">Accepted ✓</span>
                                    ) : st === 'under_review' ? (
                                        <span className="text-xs text-amber-700 font-medium shrink-0">In review</span>
                                    ) : (
                                        <span className="text-xs text-muted-foreground shrink-0">Optional</span>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                )}
            </StateCard>
        );
    }
    if (vs === 'suspended') {
        return (
            <StateCard icon={Ban} tone="red" title="Account suspended">
                <p className="text-muted-foreground">{status?.reject_reason || 'Contact support for help.'}</p>
                <Link to="/support"><Button variant="outline">Contact support</Button></Link>
            </StateCard>
        );
    }

    const fields = req?.fields || [];
    const onFile = req?.on_file || {};
    const isFlagged = (f) => vs === 'changes_requested' && fieldStatuses[f.key]?.status === 'needs_fix';
    const isApproved = (f) => vs === 'changes_requested' && fieldStatuses[f.key]?.status === 'approved';
    const isProvided = (f) => {
        if (formData[f.key]) return true;
        // Flagged items MUST be updated before resubmitting
        if (isFlagged(f)) return false;
        const of = onFile[f.key];
        if (!of?.provided) return false;
        // Old uploads don't count for camera-only fields — they must be retaken live
        return !(f.capture === 'camera' && of.capture !== 'camera');
    };
    const required = fields.filter((f) => f.required || isFlagged(f));
    const done = required.filter(isProvided).length;
    const progressPct = required.length ? Math.round((done / required.length) * 100) : 0;
    const isDriver = req?.profile === 'driver';
    const needsChoice = req?.asks_registered && registered === null;

    const handleSubmit = async () => {
        setProblems([]);
        const missing = required.filter((f) => !isProvided(f)).map((f) => f.label);
        if (missing.length) { toast.error(`Missing: ${missing.join(', ')}`); return; }
        setSubmitting(true);
        try {
            const payload = { ...formData };
            if (req?.asks_registered) payload.registered = !!registered;
            const res = await axios.post(`${API}/verification/submit`, payload);
            toast.success(res.data.message);
            setFormData({}); setPreviews({});
            await refresh();
        } catch (error) {
            const d = error.response?.data?.detail;
            if (d?.problems) { setProblems(d.problems); toast.error('Please fix the highlighted items'); }
            else toast.error(typeof d === 'string' ? d : 'Submission failed');
        } finally {
            setSubmitting(false);
        }
    };

    const renderFile = (f) => {
        const busy = uploadingKey === f.key;
        const of = onFile[f.key];
        const mode = uploadMode[f.key] || 'camera';
        const camera = (
            <CameraCapture
                facing={f.facing || 'environment'}
                guide={f.kind === 'selfie' ? 'face' : 'card'}
                label={f.kind === 'selfie' ? 'Take selfie' : 'Take photo'}
                previewUrl={previews[f.key]}
                busy={busy}
                onCapture={(file) => uploadFile(f, file, 'camera')}
            />
        );
        return (
            <div className="space-y-2">
                {of?.provided && !formData[f.key] && (
                    <p className={`text-xs ${f.capture === 'camera' && of.capture !== 'camera' ? 'text-amber-700' : 'text-emerald-700'}`}>
                        {f.capture === 'camera' && of.capture !== 'camera'
                            ? 'The file on record was uploaded — please retake it with your camera.'
                            : `On file (${of.capture === 'camera' ? 'camera' : 'uploaded'}). Capture again only to replace it.`}
                    </p>
                )}
                {f.capture === 'camera_or_upload' && (
                    <div className="inline-flex rounded-sm border text-xs overflow-hidden">
                        {[['camera', 'Take photo', Camera], ['upload', 'Upload file', Upload]].map(([m, lbl, Icon]) => (
                            <button key={m} type="button" onClick={() => setUploadMode((p) => ({ ...p, [f.key]: m }))}
                                className={`px-3 py-1 flex items-center gap-1 ${mode === m ? 'bg-primary text-primary-foreground' : 'bg-background hover:bg-muted'}`}>
                                <Icon className="w-3 h-3" /> {lbl}
                            </button>
                        ))}
                    </div>
                )}
                {f.capture === 'camera_or_upload' && mode === 'upload' ? (
                    formData[f.key] ? (
                        <div className="flex items-center gap-3 p-3 bg-emerald-50 border border-emerald-200 rounded-lg">
                            <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                            <span className="text-sm text-emerald-700 flex-1">File uploaded securely (private)</span>
                            <Button type="button" size="sm" variant="ghost" onClick={() => setFormData((p) => ({ ...p, [f.key]: null }))}>Replace</Button>
                        </div>
                    ) : (
                        <label className="flex items-center justify-center gap-2 border-2 border-dashed rounded-lg p-5 cursor-pointer hover:border-primary/50">
                            {busy ? <Loader2 className="w-5 h-5 animate-spin text-primary" /> : <Upload className="w-5 h-5 text-muted-foreground" />}
                            <span className="text-sm text-muted-foreground">{busy ? 'Uploading…' : 'Choose a photo or PDF (max 10 MB)'}</span>
                            <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" className="hidden"
                                onChange={(e) => { const file = e.target.files?.[0]; if (file) uploadFile(f, file, 'upload'); e.target.value = ''; }} />
                        </label>
                    )
                ) : camera}
            </div>
        );
    };

    return (
        <DashboardLayout>
            <div className="max-w-2xl mx-auto space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl flex items-center gap-2">
                        <ShieldCheck className="w-6 h-6 text-primary" /> Identity verification
                    </h1>
                    <p className="text-muted-foreground text-sm mt-1">
                        {req?.profile_label}: submit these for a strapQ admin to check. Photos marked "camera" must be taken live in the app.
                    </p>
                </div>

                <ProgressStepper steps={steps} />

                {['rejected', 'changes_requested'].includes(vs) && (
                    <Card className={vs === 'changes_requested' ? 'border-amber-300 bg-amber-50/60' : 'border-red-200 bg-red-50/50'}>
                        <CardContent className="pt-4 pb-4 flex items-start gap-3">
                            <AlertCircle className={`w-5 h-5 shrink-0 mt-0.5 ${vs === 'changes_requested' ? 'text-amber-600' : 'text-red-500'}`} />
                            <div>
                                <p className={`font-medium text-sm ${vs === 'changes_requested' ? 'text-amber-800' : 'text-red-700'}`}>
                                    {vs === 'rejected'
                                        ? 'Verification not approved'
                                        : flaggedCount > 0
                                            ? `${approvedCount} item${approvedCount === 1 ? '' : 's'} accepted — only fix ${flaggedCount} highlighted item${flaggedCount === 1 ? '' : 's'} below`
                                            : 'Changes requested'}
                                </p>
                                <p className={`text-sm mt-1 ${vs === 'changes_requested' ? 'text-amber-700' : 'text-red-600/80'}`}>
                                    {status?.reject_reason || 'Please update your documents and submit again.'}
                                </p>
                            </div>
                        </CardContent>
                    </Card>
                )}

                {req?.asks_registered && (
                    <Card>
                        <CardHeader className="pb-3">
                            <CardTitle className="text-base flex items-center gap-2"><Building2 className="w-5 h-5 text-primary" /> Is your business registered with CAC?</CardTitle>
                        </CardHeader>
                        <CardContent className="grid grid-cols-2 gap-3">
                            {[[true, 'Yes, registered', 'Ltd, BN or other CAC registration'], [false, 'Not registered', 'Sole trader / informal business']].map(([val, title, hint]) => (
                                <button key={String(val)} type="button" onClick={() => chooseRegistered(val)} data-testid={`registered-${val}`}
                                    className={`text-left rounded-lg border-2 p-3 ${registered === val ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/40'}`}>
                                    <div className="font-semibold text-sm">{title}</div>
                                    <div className="text-xs text-muted-foreground">{hint}</div>
                                </button>
                            ))}
                        </CardContent>
                    </Card>
                )}

                {!needsChoice && (
                    <>
                        <Card>
                            <CardContent className="pt-4 pb-4">
                                <div className="flex items-center justify-between text-sm mb-2">
                                    <span className="text-muted-foreground">Completion</span>
                                    <span className="font-medium">{done}/{required.length} required</span>
                                </div>
                                <Progress value={progressPct} className="h-2" />
                            </CardContent>
                        </Card>

                        <Card>
                            <CardHeader className="pb-3">
                                <CardTitle className="text-base flex items-center gap-2"><FileCheck className="w-5 h-5 text-primary" /> Details & documents</CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-6">
                                {fields.map((f) => {
                                    const flagged = isFlagged(f);
                                    const approved = isApproved(f) && !editingApproved[f.key];
                                    const note = fieldStatuses[f.key]?.note;
                                    return (
                                        <div
                                            key={f.key}
                                            className={`space-y-2 ${flagged ? 'p-3.5 rounded-lg border-2 border-amber-400 bg-amber-50/40' : approved ? 'p-3 rounded-lg border border-emerald-200 bg-emerald-50/30' : ''}`}
                                            data-testid={`kyc-field-${f.key}`}
                                        >
                                            <div className="flex items-center justify-between gap-2 flex-wrap">
                                                <Label className="flex items-center gap-1 flex-wrap">
                                                    {f.label}
                                                    {f.required ? <span className="text-red-500">*</span> : <span className="text-xs text-muted-foreground">(optional)</span>}
                                                    {f.capture === 'camera' && <span className="text-[10px] uppercase tracking-wide bg-primary/10 text-primary rounded px-1.5 py-0.5 ml-1">camera</span>}
                                                    {flagged && <span className="text-[10px] uppercase tracking-wide bg-amber-200 text-amber-900 rounded px-1.5 py-0.5 ml-1">needs update</span>}
                                                    {approved && <span className="text-[10px] uppercase tracking-wide bg-emerald-100 text-emerald-800 rounded px-1.5 py-0.5 ml-1">accepted ✓</span>}
                                                    {!approved && isProvided(f) && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 ml-1" />}
                                                </Label>
                                                {approved && (
                                                    <button type="button" onClick={() => setEditingApproved((p) => ({ ...p, [f.key]: true }))}
                                                        className="text-xs text-primary hover:underline">
                                                        Change
                                                    </button>
                                                )}
                                            </div>
                                            {flagged && note && (
                                                <p className="text-xs text-amber-800 font-medium flex items-center gap-1.5">
                                                    <AlertCircle className="w-3.5 h-3.5 shrink-0" /> {note}
                                                </p>
                                            )}
                                            {approved ? (
                                                <p className="text-xs text-emerald-700">
                                                    Already accepted by reviewer — no need to refill.
                                                </p>
                                            ) : (
                                                <>
                                                    {f.help && <p className="text-xs text-muted-foreground">{f.help}</p>}
                                                    {TEXT_KINDS.includes(f.kind) && (
                                                        <Input
                                                            placeholder={onFile[f.key]?.masked || onFile[f.key]?.value || f.placeholder || ''}
                                                            value={formData[f.key] || ''}
                                                            inputMode={['nin', 'bvn'].includes(f.kind) ? 'numeric' : undefined}
                                                            maxLength={['nin', 'bvn'].includes(f.kind) ? 11 : undefined}
                                                            onChange={(e) => setFormData((p) => ({ ...p, [f.key]: e.target.value }))}
                                                            className="rounded-sm h-11"
                                                        />
                                                    )}
                                                    {FILE_KINDS.includes(f.kind) && renderFile(f)}
                                                </>
                                            )}
                                        </div>
                                    );
                                })}
                            </CardContent>
                        </Card>

                        {isDriver && (
                            <Card className="border-violet-200 bg-violet-50/40">
                                <CardContent className="pt-4 pb-4 flex items-start gap-3">
                                    <Wallet className="w-5 h-5 text-violet-600 shrink-0 mt-0.5" />
                                    <div className="text-sm">
                                        <p className="font-medium">Payout bank account</p>
                                        <p className="text-muted-foreground">Add the bank account (in the same name as your NIN) where you want withdrawals paid. With your BVN it also speeds up your wallet account number.</p>
                                        <Link to="/wallet" className="text-primary text-sm font-medium hover:underline">Add payout account in Wallet →</Link>
                                    </div>
                                </CardContent>
                            </Card>
                        )}

                        {problems.length > 0 && (
                            <Card className="border-red-200 bg-red-50/60">
                                <CardContent className="pt-4 pb-4 text-sm text-red-700 space-y-1" data-testid="kyc-problems">
                                    {problems.map((p) => <p key={p}>• {p}</p>)}
                                </CardContent>
                            </Card>
                        )}

                        <Card className="bg-blue-50/50 border-blue-200">
                            <CardContent className="pt-4 pb-4 flex items-start gap-3">
                                <Info className="w-5 h-5 text-blue-500 shrink-0 mt-0.5" />
                                <p className="text-sm text-blue-700">
                                    Documents are stored in a private, encrypted vault. Only strapQ reviewers can open them, through links that expire in minutes, and every view is logged.
                                    Your NIN, BVN and licence numbers are encrypted in our database.
                                </p>
                            </CardContent>
                        </Card>

                        <Button onClick={handleSubmit} disabled={submitting || progressPct < 100 || !!uploadingKey} className="w-full h-12 text-base" data-testid="kyc-submit">
                            {submitting ? <Loader2 className="w-5 h-5 animate-spin" /> : (<><ShieldCheck className="w-5 h-5 mr-2" /> Submit for verification</>)}
                        </Button>
                    </>
                )}
            </div>
        </DashboardLayout>
    );
}
