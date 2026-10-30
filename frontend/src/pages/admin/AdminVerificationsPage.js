import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import {
    Table, TableBody, TableCell, TableHead,
    TableHeader, TableRow
} from '@/components/ui/table';
import { toast } from 'sonner';
import {
    ShieldCheck, CheckCircle2, XCircle, AlertCircle,
    Loader2, Eye, Camera, FileText, User,
    ChevronDown, ChevronUp
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function AdminVerificationsPage() {
    const [verifications, setVerifications] = useState([]);
    const [loading, setLoading] = useState(true);
    const [filter, setFilter] = useState('under_review');
    const [expandedId, setExpandedId] = useState(null);
    const [rejectReason, setRejectReason] = useState('');
    const [actionLoading, setActionLoading] = useState(null);

    const fetchVerifications = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/admin/verifications?status_filter=${filter}`);
            setVerifications(res.data.verifications || []);
        } catch (error) {
            console.error('Failed to fetch verifications:', error);
        } finally {
            setLoading(false);
        }
    }, [filter]);

    useEffect(() => { fetchVerifications(); }, [fetchVerifications]);

    const handleAction = async (userId, action) => {
        if (action === 'reject' && !rejectReason.trim()) {
            toast.error('Please provide a rejection reason');
            return;
        }

        setActionLoading(userId);
        try {
            await axios.post(`${API}/admin/verifications/${userId}/review`, {
                action,
                reject_reason: action !== 'approve' ? rejectReason : null,
            });
            toast.success(`User ${action === 'approve' ? 'approved' : action === 'reject' ? 'rejected' : 'updated'}`);
            setRejectReason('');
            setExpandedId(null);
            fetchVerifications();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Action failed');
        } finally {
            setActionLoading(null);
        }
    };

    const ROLE_LABELS = {
        merchant: 'Merchant', provider: 'Provider',
        driver: 'Driver', basic: 'Basic',
    };

    return (
        <AdminLayout>
            <div className="space-y-6">
                {/* Header */}
                <div>
                    <h1 className="font-heading font-bold text-2xl text-foreground flex items-center gap-2">
                        <ShieldCheck className="w-6 h-6 text-primary" />
                        Verification Queue
                    </h1>
                    <p className="text-muted-foreground text-sm mt-1">Review and approve user identity documents</p>
                </div>

                {/* Filters */}
                <div className="flex gap-2 flex-wrap">
                    {[
                        { value: 'under_review', label: 'Pending Review', color: 'amber' },
                        { value: 'verified', label: 'Approved', color: 'emerald' },
                        { value: 'rejected', label: 'Rejected', color: 'red' },
                        { value: 'all', label: 'All', color: 'slate' },
                    ].map(f => (
                        <Button
                            key={f.value}
                            variant={filter === f.value ? 'default' : 'outline'}
                            size="sm"
                            onClick={() => setFilter(f.value)}
                            className={filter === f.value ? 'bg-primary text-white' : ''}
                        >
                            {f.label}
                            {f.value === 'under_review' && verifications.length > 0 && filter === 'under_review' && (
                                <Badge className="ml-2 bg-white text-primary text-[10px] px-1.5 py-0">{verifications.length}</Badge>
                            )}
                        </Button>
                    ))}
                </div>

                {/* Verification Cards */}
                {loading ? (
                    <div className="flex items-center justify-center py-16">
                        <Loader2 className="w-6 h-6 animate-spin text-primary" />
                    </div>
                ) : verifications.length === 0 ? (
                    <Card>
                        <CardContent className="pt-12 pb-12 text-center">
                            <ShieldCheck className="w-12 h-12 text-emerald-300 mx-auto mb-3" />
                            <p className="text-muted-foreground">No verifications in this queue</p>
                        </CardContent>
                    </Card>
                ) : (
                    <div className="space-y-4">
                        {verifications.map((v) => {
                            const isExpanded = expandedId === v.id;
                            const docs = v.documents || {};
                            return (
                                <Card key={v.id} className={`transition-all ${isExpanded ? 'border-primary/30 shadow-md' : ''}`}>
                                    <CardContent className="pt-5">
                                        {/* Summary Row */}
                                        <div className="flex items-center justify-between">
                                            <div className="flex items-center gap-4">
                                                <div className="w-10 h-10 bg-primary/10 rounded-full flex items-center justify-center">
                                                    <User className="w-5 h-5 text-primary" />
                                                </div>
                                                <div>
                                                    <p className="font-medium text-sm">{v.full_name}</p>
                                                    <p className="text-xs text-muted-foreground">{v.email}</p>
                                                </div>
                                                <Badge className="bg-primary/10 text-primary hover:bg-primary/10">
                                                    {ROLE_LABELS[v.role] || v.role}
                                                </Badge>
                                                {v.driver_type && (
                                                    <Badge variant="outline" className="text-xs">{v.driver_type}</Badge>
                                                )}
                                            </div>
                                            <div className="flex items-center gap-2">
                                                {v.submitted_at && (
                                                    <span className="text-xs text-muted-foreground hidden sm:block">
                                                        {new Date(v.submitted_at).toLocaleDateString()}
                                                    </span>
                                                )}
                                                <Button
                                                    variant="ghost"
                                                    size="sm"
                                                    onClick={() => setExpandedId(isExpanded ? null : v.id)}
                                                    className="text-primary"
                                                >
                                                    {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                                                </Button>
                                            </div>
                                        </div>

                                        {/* Expanded Details */}
                                        {isExpanded && (
                                            <div className="mt-5 pt-5 border-t space-y-5">
                                                {/* Documents Grid */}
                                                <div>
                                                    <h4 className="text-sm font-medium mb-3 flex items-center gap-2">
                                                        <FileText className="w-4 h-4 text-primary" />
                                                        Submitted Documents
                                                    </h4>
                                                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                                                        {docs.director_name && (
                                                            <div className="bg-muted/50 rounded-lg p-3">
                                                                <p className="text-xs text-muted-foreground">Director Name</p>
                                                                <p className="font-medium text-sm mt-0.5">{docs.director_name}</p>
                                                            </div>
                                                        )}
                                                        {docs.nin_number && (
                                                            <div className="bg-muted/50 rounded-lg p-3">
                                                                <p className="text-xs text-muted-foreground">NIN Number</p>
                                                                <p className="font-mono font-medium text-sm mt-0.5">{docs.nin_number}</p>
                                                            </div>
                                                        )}
                                                        {docs.cac_number && (
                                                            <div className="bg-muted/50 rounded-lg p-3">
                                                                <p className="text-xs text-muted-foreground">CAC Number</p>
                                                                <p className="font-mono font-medium text-sm mt-0.5">{docs.cac_number}</p>
                                                            </div>
                                                        )}
                                                        {docs.licence_number && (
                                                            <div className="bg-muted/50 rounded-lg p-3">
                                                                <p className="text-xs text-muted-foreground">Licence Number</p>
                                                                <p className="font-mono font-medium text-sm mt-0.5">{docs.licence_number}</p>
                                                            </div>
                                                        )}
                                                        <div className="bg-muted/50 rounded-lg p-3">
                                                            <p className="text-xs text-muted-foreground">NIN Document</p>
                                                            {docs.nin_doc_url ? (
                                                                <a href={docs.nin_doc_url} target="_blank" rel="noreferrer" className="text-primary text-sm font-medium hover:underline flex items-center gap-1 mt-0.5">
                                                                    <Eye className="w-3 h-3" /> View Document
                                                                </a>
                                                            ) : (
                                                                <p className="text-sm text-red-500 mt-0.5">Not uploaded</p>
                                                            )}
                                                        </div>
                                                        <div className="bg-muted/50 rounded-lg p-3">
                                                            <p className="text-xs text-muted-foreground">Selfie</p>
                                                            {docs.selfie_photo_url ? (
                                                                <div className="flex items-center gap-2 mt-0.5">
                                                                    <Camera className="w-3 h-3 text-emerald-500" />
                                                                    <span className="text-sm text-emerald-600 font-medium">Captured</span>
                                                                    {docs.selfie_liveness_passed && (
                                                                        <Badge className="bg-emerald-100 text-emerald-700 text-[10px] px-1 py-0 hover:bg-emerald-100">Liveness OK</Badge>
                                                                    )}
                                                                </div>
                                                            ) : (
                                                                <p className="text-sm text-muted-foreground mt-0.5">Not required / Not uploaded</p>
                                                            )}
                                                        </div>
                                                    </div>
                                                </div>

                                                {/* Action Buttons */}
                                                {v.verification_status === 'under_review' && (
                                                    <div className="space-y-3">
                                                        <Textarea
                                                            placeholder="Reason for rejection or notes (required for reject/partial)..."
                                                            value={rejectReason}
                                                            onChange={(e) => setRejectReason(e.target.value)}
                                                            className="min-h-[60px]"
                                                        />
                                                        <div className="flex flex-wrap gap-2">
                                                            <Button
                                                                onClick={() => handleAction(v.id, 'approve')}
                                                                disabled={actionLoading === v.id}
                                                                className="bg-emerald-600 hover:bg-emerald-700 text-white"
                                                            >
                                                                {actionLoading === v.id ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4 mr-2" />}
                                                                Approve
                                                            </Button>
                                                            <Button
                                                                variant="outline"
                                                                onClick={() => handleAction(v.id, 'partial_approve')}
                                                                disabled={actionLoading === v.id}
                                                                className="border-amber-300 text-amber-700 hover:bg-amber-50"
                                                            >
                                                                <AlertCircle className="w-4 h-4 mr-2" />
                                                                Needs Changes
                                                            </Button>
                                                            <Button
                                                                variant="outline"
                                                                onClick={() => handleAction(v.id, 'reject')}
                                                                disabled={actionLoading === v.id}
                                                                className="border-red-300 text-red-700 hover:bg-red-50"
                                                            >
                                                                <XCircle className="w-4 h-4 mr-2" />
                                                                Reject
                                                            </Button>
                                                        </div>
                                                    </div>
                                                )}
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
