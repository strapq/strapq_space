import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
    Table, TableBody, TableCell, TableHead,
    TableHeader, TableRow
} from '@/components/ui/table';
import {
    ShoppingCart, ChevronLeft, ChevronRight,
    Loader2, Eye, MapPin, Clock, Package
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const ORDER_STATUS = {
    pending: { label: 'Pending', className: 'bg-slate-100 text-slate-600 hover:bg-slate-100' },
    matched: { label: 'Matched', className: 'bg-primary/10 text-primary hover:bg-primary/10' },
    in_transit: { label: 'In Transit', className: 'bg-amber-100 text-amber-700 hover:bg-amber-100' },
    delivered: { label: 'Delivered', className: 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100' },
    cancelled: { label: 'Cancelled', className: 'bg-red-100 text-red-700 hover:bg-red-100' },
    stored: { label: 'Stored', className: 'bg-purple-100 text-purple-700 hover:bg-purple-100' },
};

const SETTLEMENT_STATUS = {
    pending: { label: 'Pending', className: 'bg-slate-100 text-slate-600 hover:bg-slate-100' },
    settled: { label: 'Settled', className: 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100' },
    overdue: { label: 'Overdue', className: 'bg-red-100 text-red-700 hover:bg-red-100' },
    reconciled: { label: 'Reconciled', className: 'bg-primary/10 text-primary hover:bg-primary/10' },
};

export default function AdminOrdersPage() {
    const [orders, setOrders] = useState([]);
    const [loading, setLoading] = useState(true);
    const [page, setPage] = useState(1);
    const [statusFilter, setStatusFilter] = useState('');
    const [settlementFilter, setSettlementFilter] = useState('');
    const [selectedOrder, setSelectedOrder] = useState(null);

    const fetchOrders = useCallback(async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams({ page, limit: 20 });
            if (statusFilter) params.set('status_filter', statusFilter);
            if (settlementFilter) params.set('settlement_filter', settlementFilter);
            const res = await axios.get(`${API}/admin/orders?${params}`);
            setOrders(res.data.orders || []);
        } catch (error) {
            console.error('Failed to fetch orders:', error);
        } finally {
            setLoading(false);
        }
    }, [page, statusFilter, settlementFilter]);

    useEffect(() => { fetchOrders(); }, [fetchOrders]);

    return (
        <AdminLayout>
            <div className="space-y-6">
                {/* Header */}
                <div>
                    <h1 className="font-heading font-bold text-2xl text-foreground flex items-center gap-2">
                        <ShoppingCart className="w-6 h-6 text-primary" />
                        Orders Monitor
                    </h1>
                    <p className="text-muted-foreground text-sm mt-1">Track all platform orders and delivery status</p>
                </div>

                {/* Filters */}
                <Card>
                    <CardContent className="pt-4 pb-4 space-y-3">
                        <div>
                            <p className="text-xs font-medium text-muted-foreground mb-2">Order Status</p>
                            <div className="flex gap-2 flex-wrap">
                                {['', 'pending', 'matched', 'in_transit', 'delivered', 'cancelled'].map(f => (
                                    <Button
                                        key={f}
                                        variant={statusFilter === f ? 'default' : 'outline'}
                                        size="sm"
                                        onClick={() => { setStatusFilter(f); setPage(1); }}
                                        className={statusFilter === f ? 'bg-primary text-white' : ''}
                                    >
                                        {f === '' ? 'All' : ORDER_STATUS[f]?.label || f}
                                    </Button>
                                ))}
                            </div>
                        </div>
                        <div>
                            <p className="text-xs font-medium text-muted-foreground mb-2">Settlement</p>
                            <div className="flex gap-2 flex-wrap">
                                {['', 'pending', 'settled', 'overdue', 'reconciled'].map(f => (
                                    <Button
                                        key={`s-${f}`}
                                        variant={settlementFilter === f ? 'default' : 'outline'}
                                        size="sm"
                                        onClick={() => { setSettlementFilter(f); setPage(1); }}
                                        className={settlementFilter === f ? 'bg-primary text-white' : ''}
                                    >
                                        {f === '' ? 'All' : SETTLEMENT_STATUS[f]?.label || f}
                                    </Button>
                                ))}
                            </div>
                        </div>
                    </CardContent>
                </Card>

                {/* Orders Table */}
                <Card>
                    <CardContent className="pt-0 px-0">
                        {loading ? (
                            <div className="flex items-center justify-center py-16">
                                <Loader2 className="w-6 h-6 animate-spin text-primary" />
                            </div>
                        ) : orders.length === 0 ? (
                            <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
                                <Package className="w-10 h-10 mb-3 opacity-30" />
                                <p>No orders found</p>
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <Table>
                                    <TableHeader>
                                        <TableRow className="bg-muted/30">
                                            <TableHead className="font-semibold">Tracking</TableHead>
                                            <TableHead className="font-semibold">Type</TableHead>
                                            <TableHead className="font-semibold">Status</TableHead>
                                            <TableHead className="font-semibold text-right">Delivery Fee</TableHead>
                                            <TableHead className="font-semibold text-right">Commission</TableHead>
                                            <TableHead className="font-semibold">Payment</TableHead>
                                            <TableHead className="font-semibold">Settlement</TableHead>
                                            <TableHead className="font-semibold">Deadline</TableHead>
                                            <TableHead className="font-semibold">Created</TableHead>
                                            <TableHead className="font-semibold text-center">Details</TableHead>
                                        </TableRow>
                                    </TableHeader>
                                    <TableBody>
                                        {orders.map((o) => {
                                            const status = ORDER_STATUS[o.status] || ORDER_STATUS.pending;
                                            const settlement = SETTLEMENT_STATUS[o.settlement_status] || SETTLEMENT_STATUS.pending;
                                            return (
                                                <TableRow key={o.id} className="hover:bg-muted/20">
                                                    <TableCell>
                                                        <span className="font-mono text-sm font-medium text-primary">{o.tracking_code}</span>
                                                    </TableCell>
                                                    <TableCell>
                                                        <span className="text-sm capitalize">{o.order_type || 'delivery'}</span>
                                                    </TableCell>
                                                    <TableCell>
                                                        <Badge className={status.className}>{status.label}</Badge>
                                                    </TableCell>
                                                    <TableCell className="text-right font-mono text-sm">
                                                        {o.delivery_fee ? `₦${o.delivery_fee.toLocaleString()}` : '—'}
                                                    </TableCell>
                                                    <TableCell className="text-right">
                                                        {o.commission_deducted ? (
                                                            <span className="text-emerald-600 font-mono text-sm">₦{(o.commission_amount || 0).toLocaleString()}</span>
                                                        ) : o.commission_amount ? (
                                                            <span className="text-amber-600 font-mono text-sm">₦{o.commission_amount.toLocaleString()}</span>
                                                        ) : '—'}
                                                    </TableCell>
                                                    <TableCell>
                                                        <div className="text-xs">
                                                            <p className="capitalize">{o.payment_method || '—'}</p>
                                                            <p className="text-muted-foreground capitalize">{o.payment_bearer || '—'}</p>
                                                        </div>
                                                    </TableCell>
                                                    <TableCell>
                                                        <Badge className={settlement.className}>{settlement.label}</Badge>
                                                    </TableCell>
                                                    <TableCell className="text-xs text-muted-foreground">
                                                        {o.settlement_deadline
                                                            ? new Date(o.settlement_deadline).toLocaleDateString()
                                                            : '—'}
                                                    </TableCell>
                                                    <TableCell className="text-xs text-muted-foreground">
                                                        {o.created_at ? new Date(o.created_at).toLocaleDateString() : '—'}
                                                    </TableCell>
                                                    <TableCell className="text-center">
                                                        <Button
                                                            variant="ghost"
                                                            size="sm"
                                                            onClick={() => setSelectedOrder(selectedOrder?.id === o.id ? null : o)}
                                                            className="text-primary hover:text-primary hover:bg-primary/10"
                                                        >
                                                            <Eye className="w-4 h-4" />
                                                        </Button>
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

                {/* Detail Panel */}
                {selectedOrder && (
                    <Card className="border-primary/20">
                        <CardContent className="pt-5">
                            <div className="flex items-center justify-between mb-4">
                                <h3 className="font-semibold text-sm flex items-center gap-2">
                                    <Package className="w-4 h-4 text-primary" />
                                    Order {selectedOrder.tracking_code}
                                </h3>
                                <Button variant="ghost" size="sm" onClick={() => setSelectedOrder(null)}>×</Button>
                            </div>
                            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                                {[
                                    { label: 'Merchant ID', value: selectedOrder.merchant_id?.slice(0, 8) + '...' || '—' },
                                    { label: 'Driver ID', value: selectedOrder.assigned_driver_id?.slice(0, 8) + '...' || 'Unassigned' },
                                    { label: 'Total Price', value: `₦${(selectedOrder.total_price || 0).toLocaleString()}` },
                                    { label: 'Delivery Fee', value: `₦${(selectedOrder.delivery_fee || 0).toLocaleString()}` },
                                    { label: 'Commission', value: `₦${(selectedOrder.commission_amount || 0).toLocaleString()}` },
                                    { label: 'Deducted', value: selectedOrder.commission_deducted ? 'Yes' : 'No' },
                                    { label: 'Payment Method', value: selectedOrder.payment_method || '—' },
                                    { label: 'Payment Bearer', value: selectedOrder.payment_bearer || '—' },
                                ].map(item => (
                                    <div key={item.label} className="bg-muted/50 rounded-lg p-3">
                                        <p className="text-xs text-muted-foreground">{item.label}</p>
                                        <p className="font-medium text-sm mt-0.5 capitalize">{item.value}</p>
                                    </div>
                                ))}
                            </div>
                        </CardContent>
                    </Card>
                )}
            </div>
        </AdminLayout>
    );
}
