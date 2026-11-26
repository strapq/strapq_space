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
    Clock, AlertTriangle, CheckCircle2, Loader2,
    FileWarning, ChevronLeft, ChevronRight, Package,
    RefreshCw, Gavel
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function AdminSettlementsPage() {
    const [orders, setOrders] = useState([]);
    const [loading, setLoading] = useState(true);
    const [page, setPage] = useState(1);
    const [filter, setFilter] = useState('overdue');
    const [reconcileId, setReconcileId] = useState(null);
    const [reconcileNotes, setReconcileNotes] = useState('');
    const [reconcileAmount, setReconcileAmount] = useState('');
    const [reconciling, setReconciling] = useState(false);

    const fetchOrders = useCallback(async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams({ page, limit: 20, settlement_filter: filter });
            const res = await axios.get(`${API}/admin/orders?${params}`);
            setOrders(res.data.orders || []);
        } catch (error) {
            console.error('Failed to fetch settlement orders:', error);
        } finally {
            setLoading(false);
        }
    }, [page, filter]);

    useEffect(() => { fetchOrders(); }, [fetchOrders]);

    const handleReconcile = async (orderId) => {
        if (!reconcileNotes.trim()) {
            toast.error('Notes are required for reconciliation');
            return;
        }

        setReconciling(true);
        try {
            await axios.post(`${API}/admin/orders/${orderId}/reconcile`, {
                notes: reconcileNotes,
                adjusted_amount: reconcileAmount ? parseFloat(reconcileAmount) : null,
            });
            toast.success('Order reconciled successfully');
            setReconcileId(null);
            setReconcileNotes('');
            setReconcileAmount('');
            fetchOrders();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Reconciliation failed');
        } finally {
            setReconciling(false);
        }
    };

    const SETTLEMENT_BADGES = {
        pending: { label: 'Pending', className: 'bg-slate-100 text-slate-600 hover:bg-slate-100' },
        settled: { label: 'Settled', className: 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100' },
        overdue: { label: 'Overdue', className: 'bg-red-100 text-red-700 hover:bg-red-100' },
        reconciled: { label: 'Reconciled', className: 'bg-primary/10 text-primary hover:bg-primary/10' },
    };

    return (
        <AdminLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl text-foreground flex items-center gap-2">
                            <Clock className="w-6 h-6 text-primary" />
                            Settlement Reconciliation
                        </h1>
                        <p className="text-muted-foreground text-sm mt-1">Manage overdue settlements and manual reconciliation</p>
                    </div>
                    <Button variant="outline" size="sm" onClick={fetchOrders}>
                        <RefreshCw className="w-4 h-4 mr-2" /> Refresh
                    </Button>
                </div>

                {/* Info Banner */}
                <Card className="bg-primary/5 border-primary/10">
                    <CardContent className="pt-4 pb-4 flex items-start gap-3">
                        <FileWarning className="w-5 h-5 text-primary shrink-0 mt-0.5" />
                        <div className="text-sm">
                            <p className="font-medium text-foreground">Settlement Policy</p>
                            <p className="text-muted-foreground mt-0.5">
                                strapQ deducts its 2% commission from the driver's wallet <strong>when the job is accepted</strong> (refunded if released or cancelled before pickup).
                                Providers must withdraw remaining funds within <strong>7 days</strong>. 
                                After 7 days, orders are flagged as overdue and require manual reconciliation.
                                StrapQ is not obligated to pay the full amount for overdue settlements.
                            </p>
                        </div>
                    </CardContent>
                </Card>

                {/* Filters */}
                <div className="flex gap-2 flex-wrap">
                    {[
                        { value: 'overdue', label: 'Overdue', icon: AlertTriangle },
                        { value: 'settled', label: 'Settled', icon: CheckCircle2 },
                        { value: 'reconciled', label: 'Reconciled', icon: Gavel },
                    ].map(f => (
                        <Button
                            key={f.value}
                            variant={filter === f.value ? 'default' : 'outline'}
                            size="sm"
                            onClick={() => { setFilter(f.value); setPage(1); }}
                            className={filter === f.value ? 'bg-primary text-white' : ''}
                        >
                            <f.icon className="w-4 h-4 mr-1" />
                            {f.label}
                        </Button>
                    ))}
                </div>

                {/* Orders Table */}
                <Card>
                    <CardContent className="pt-0 px-0">
                        {loading ? (
                            <div className="flex items-center justify-center py-16">
                                <Loader2 className="w-6 h-6 animate-spin text-primary" />
                            </div>
                        ) : orders.length === 0 ? (
                            <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
                                <CheckCircle2 className="w-10 h-10 mb-3 text-emerald-300" />
                                <p>No {filter} settlements</p>
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <Table>
                                    <TableHeader>
                                        <TableRow className="bg-muted/30">
                                            <TableHead className="font-semibold">Tracking</TableHead>
                                            <TableHead className="font-semibold">Status</TableHead>
                                            <TableHead className="font-semibold text-right">Delivery Fee</TableHead>
                                            <TableHead className="font-semibold text-right">Commission</TableHead>
                                            <TableHead className="font-semibold">Deadline</TableHead>
                                            <TableHead className="font-semibold">Settlement</TableHead>
                                            <TableHead className="font-semibold text-center">Action</TableHead>
                                        </TableRow>
                                    </TableHeader>
                                    <TableBody>
                                        {orders.map((o) => {
                                            const settlement = SETTLEMENT_BADGES[o.settlement_status] || SETTLEMENT_BADGES.pending;
                                            const isOverdue = o.settlement_status === 'overdue';
                                            return (
                                                <TableRow key={o.id} className={isOverdue ? 'bg-red-50/30' : 'hover:bg-muted/20'}>
                                                    <TableCell>
                                                        <span className="font-mono text-sm font-medium text-primary">{o.tracking_code}</span>
                                                    </TableCell>
                                                    <TableCell>
                                                        <span className="text-sm capitalize">{o.status}</span>
                                                    </TableCell>
                                                    <TableCell className="text-right font-mono text-sm">
                                                        ₦{(o.delivery_fee || 0).toLocaleString()}
                                                    </TableCell>
                                                    <TableCell className="text-right font-mono text-sm">
                                                        ₦{(o.commission_amount || 0).toLocaleString()}
                                                        {o.commission_deducted && (
                                                            <Badge className="ml-1 bg-emerald-100 text-emerald-700 text-[9px] px-1 py-0 hover:bg-emerald-100">Paid</Badge>
                                                        )}
                                                    </TableCell>
                                                    <TableCell className="text-sm">
                                                        {o.settlement_deadline ? (
                                                            <span className={isOverdue ? 'text-red-600 font-medium' : 'text-muted-foreground'}>
                                                                {new Date(o.settlement_deadline).toLocaleDateString()}
                                                            </span>
                                                        ) : '—'}
                                                    </TableCell>
                                                    <TableCell>
                                                        <Badge className={settlement.className}>{settlement.label}</Badge>
                                                    </TableCell>
                                                    <TableCell className="text-center">
                                                        {isOverdue && (
                                                            <Button
                                                                variant="outline"
                                                                size="sm"
                                                                onClick={() => setReconcileId(reconcileId === o.id ? null : o.id)}
                                                                className="text-primary border-primary/30 hover:bg-primary/5"
                                                            >
                                                                <Gavel className="w-4 h-4 mr-1" />
                                                                Reconcile
                                                            </Button>
                                                        )}
                                                    </TableCell>
                                                </TableRow>
                                            );
                                        })}
                                    </TableBody>
                                </Table>
                            </div>
                        )}

                        {/* Pagination */}
                        <div className="flex items-center justify-between px-6 py-3 border-t">
                            <p className="text-sm text-muted-foreground">
                                Page {page} &bull; {orders.length} orders
                            </p>
                            <div className="flex gap-2">
                                <Button variant="outline" size="sm" onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}>
                                    <ChevronLeft className="w-4 h-4" />
                                </Button>
                                <Button variant="outline" size="sm" onClick={() => setPage(p => p + 1)} disabled={orders.length < 20}>
                                    <ChevronRight className="w-4 h-4" />
                                </Button>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                {/* Reconciliation Form */}
                {reconcileId && (
                    <Card className="border-primary/20">
                        <CardHeader className="pb-3">
                            <CardTitle className="text-base flex items-center gap-2">
                                <Gavel className="w-5 h-5 text-primary" />
                                Reconcile Order
                            </CardTitle>
                        </CardHeader>
                        <CardContent className="space-y-4">
                            <p className="text-sm text-muted-foreground">
                                This order has exceeded the 7-day settlement window. Document the circumstances 
                                and optionally adjust the payout amount.
                            </p>
                            <div className="space-y-2">
                                <Label>Notes (required)</Label>
                                <Textarea
                                    placeholder="Describe the circumstances, resolution, and any communication with the provider..."
                                    value={reconcileNotes}
                                    onChange={(e) => setReconcileNotes(e.target.value)}
                                    className="min-h-[80px]"
                                />
                            </div>
                            <div className="space-y-2">
                                <Label>Adjusted Amount (optional)</Label>
                                <Input
                                    type="number"
                                    placeholder="Leave blank for original amount"
                                    value={reconcileAmount}
                                    onChange={(e) => setReconcileAmount(e.target.value)}
                                    className="rounded-sm h-11 max-w-xs"
                                />
                                <p className="text-xs text-muted-foreground">
                                    If StrapQ is not paying the full amount, enter the adjusted payout here.
                                </p>
                            </div>
                            <div className="flex gap-2">
                                <Button variant="outline" onClick={() => { setReconcileId(null); setReconcileNotes(''); setReconcileAmount(''); }}>
                                    Cancel
                                </Button>
                                <Button
                                    onClick={() => handleReconcile(reconcileId)}
                                    disabled={reconciling}
                                    className="bg-primary text-white"
                                >
                                    {reconciling ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Gavel className="w-4 h-4 mr-2" />}
                                    Confirm Reconciliation
                                </Button>
                            </div>
                        </CardContent>
                    </Card>
                )}
            </div>
        </AdminLayout>
    );
}
