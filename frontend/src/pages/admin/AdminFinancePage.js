import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import {
    Table, TableBody, TableCell, TableHead,
    TableHeader, TableRow
} from '@/components/ui/table';
import { toast } from 'sonner';
import {
    Wallet, TrendingUp, AlertTriangle, Loader2,
    Banknote, ShieldAlert, ArrowDownToLine, RefreshCw
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function AdminFinancePage() {
    const [overview, setOverview] = useState(null);
    const [loading, setLoading] = useState(true);
    const [runningSettlement, setRunningSettlement] = useState(false);

    const fetchData = useCallback(async () => {
        setLoading(true);
        try {
            const res = await axios.get(`${API}/admin/overview`);
            setOverview(res.data);
        } catch (error) {
            console.error('Failed to fetch finance data:', error);
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { fetchData(); }, [fetchData]);

    const runSettlementCheck = async () => {
        setRunningSettlement(true);
        try {
            const res = await axios.post(`${API}/admin/run-settlement-check`);
            const r = res.data.results;
            toast.success(
                `Settlement check complete: ${r.commissions_deducted} commissions, ${r.settlements_flagged} flagged, ${r.negotiations_expired} expired`
            );
            fetchData();
        } catch (error) {
            toast.error('Settlement check failed');
        } finally {
            setRunningSettlement(false);
        }
    };

    if (loading) {
        return (
            <AdminLayout>
                <div className="flex items-center justify-center h-64">
                    <Loader2 className="w-6 h-6 animate-spin text-primary" />
                </div>
            </AdminLayout>
        );
    }

    const finance = overview?.finance || {};

    return (
        <AdminLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl text-foreground flex items-center gap-2">
                            <Wallet className="w-6 h-6 text-primary" />
                            Finance Dashboard
                        </h1>
                        <p className="text-muted-foreground text-sm mt-1">Commissions, settlements, and debt management</p>
                    </div>
                    <div className="flex gap-2">
                        <Button variant="outline" size="sm" onClick={fetchData}>
                            <RefreshCw className="w-4 h-4 mr-2" /> Refresh
                        </Button>
                        <Button
                            onClick={runSettlementCheck}
                            disabled={runningSettlement}
                            size="sm"
                            className="bg-primary text-white"
                        >
                            {runningSettlement ? (
                                <Loader2 className="w-4 h-4 animate-spin mr-2" />
                            ) : (
                                <ArrowDownToLine className="w-4 h-4 mr-2" />
                            )}
                            Run Settlement Check
                        </Button>
                    </div>
                </div>

                {/* Finance Metrics */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                    <Card className="relative overflow-hidden">
                        <div className="absolute top-0 right-0 w-16 h-16 rounded-bl-[40px] bg-primary/5" />
                        <CardContent className="pt-5">
                            <div className="flex items-center gap-2 text-sm text-muted-foreground mb-1">
                                <Banknote className="w-4 h-4" />
                                Total Commissions
                            </div>
                            <p className="font-heading font-bold text-2xl text-primary">
                                ₦{(finance.total_commissions || 0).toLocaleString()}
                            </p>
                            <p className="text-xs text-muted-foreground mt-1">2% per delivery</p>
                        </CardContent>
                    </Card>

                    <Card className={finance.overdue_settlements > 0 ? 'border-red-200' : ''}>
                        <CardContent className="pt-5">
                            <div className="flex items-center gap-2 text-sm text-muted-foreground mb-1">
                                <AlertTriangle className="w-4 h-4" />
                                Overdue Settlements
                            </div>
                            <p className={`font-heading font-bold text-2xl ${finance.overdue_settlements > 0 ? 'text-red-600' : 'text-emerald-600'}`}>
                                {finance.overdue_settlements || 0}
                            </p>
                            <p className="text-xs text-muted-foreground mt-1">Past 7-day window</p>
                        </CardContent>
                    </Card>

                    <Card className={finance.total_outstanding_debt > 0 ? 'border-amber-200' : ''}>
                        <CardContent className="pt-5">
                            <div className="flex items-center gap-2 text-sm text-muted-foreground mb-1">
                                <ShieldAlert className="w-4 h-4" />
                                Outstanding Debt
                            </div>
                            <p className={`font-heading font-bold text-2xl ${finance.total_outstanding_debt > 0 ? 'text-amber-600' : 'text-emerald-600'}`}>
                                ₦{(finance.total_outstanding_debt || 0).toLocaleString()}
                            </p>
                            <p className="text-xs text-muted-foreground mt-1">Provider debt (max ₦2,000 each)</p>
                        </CardContent>
                    </Card>

                    <Card>
                        <CardContent className="pt-5">
                            <div className="flex items-center gap-2 text-sm text-muted-foreground mb-1">
                                <ShieldAlert className="w-4 h-4" />
                                Blocked Users
                            </div>
                            <p className={`font-heading font-bold text-2xl ${finance.debt_blocked_users > 0 ? 'text-red-600' : 'text-emerald-600'}`}>
                                {finance.debt_blocked_users || 0}
                            </p>
                            <p className="text-xs text-muted-foreground mt-1">Exceeded debt limit</p>
                        </CardContent>
                    </Card>
                </div>

                {/* Commission Breakdown */}
                <Card>
                    <CardHeader className="pb-3">
                        <CardTitle className="text-base flex items-center gap-2">
                            <TrendingUp className="w-5 h-5 text-primary" />
                            Commission Structure
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                            <div className="bg-primary/5 rounded-xl p-5 border border-primary/10">
                                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center mb-3">
                                    <Banknote className="w-5 h-5 text-primary" />
                                </div>
                                <h4 className="font-semibold text-sm">Commission Rate</h4>
                                <p className="font-heading font-bold text-3xl text-primary mt-1">2%</p>
                                <p className="text-xs text-muted-foreground mt-2">Applied to delivery fee on every completed order</p>
                            </div>
                            <div className="bg-muted/50 rounded-xl p-5">
                                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center mb-3">
                                    <ArrowDownToLine className="w-5 h-5 text-primary" />
                                </div>
                                <h4 className="font-semibold text-sm">Deduction Window</h4>
                                <p className="font-heading font-bold text-3xl text-foreground mt-1">24h</p>
                                <p className="text-xs text-muted-foreground mt-2">strapQ deducts its commission from the driver's wallet when the job is accepted (refunded if released before pickup)</p>
                            </div>
                            <div className="bg-muted/50 rounded-xl p-5">
                                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center mb-3">
                                    <Wallet className="w-5 h-5 text-primary" />
                                </div>
                                <h4 className="font-semibold text-sm">Settlement Window</h4>
                                <p className="font-heading font-bold text-3xl text-foreground mt-1">7 days</p>
                                <p className="text-xs text-muted-foreground mt-2">Provider must withdraw within 7 days of payment</p>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                {/* Wallet Minimums */}
                <Card>
                    <CardHeader className="pb-3">
                        <CardTitle className="text-base">Wallet Requirements</CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                            <div className="flex items-center gap-4 p-4 bg-muted/50 rounded-xl">
                                <div className="w-12 h-12 bg-amber-100 rounded-xl flex items-center justify-center shrink-0">
                                    <span className="font-heading font-bold text-amber-700">₦300</span>
                                </div>
                                <div>
                                    <p className="font-medium text-sm">Independent Driver</p>
                                    <p className="text-xs text-muted-foreground">Minimum wallet balance to accept jobs</p>
                                </div>
                            </div>
                            <div className="flex items-center gap-4 p-4 bg-muted/50 rounded-xl">
                                <div className="w-12 h-12 bg-emerald-100 rounded-xl flex items-center justify-center shrink-0">
                                    <span className="font-heading font-bold text-emerald-700">₦1k</span>
                                </div>
                                <div>
                                    <p className="font-medium text-sm">Logistics Provider</p>
                                    <p className="text-xs text-muted-foreground">Master wallet minimum balance</p>
                                </div>
                            </div>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </AdminLayout>
    );
}
