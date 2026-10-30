import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
    Users, ShoppingCart, Wallet, AlertTriangle,
    TrendingUp, ShieldCheck, Clock, ArrowUpRight,
    Loader2, UserCheck, Truck, Store
} from 'lucide-react';
import { Link } from 'react-router-dom';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

function MetricCard({ title, value, subtitle, icon: Icon, trend, color = 'primary', link }) {
    const colorMap = {
        primary: 'bg-primary/10 text-primary',
        emerald: 'bg-emerald-100 text-emerald-600',
        amber: 'bg-amber-100 text-amber-600',
        red: 'bg-red-100 text-red-600',
    };

    const content = (
        <Card className="hover:shadow-md transition-shadow group relative overflow-hidden">
            <div className={`absolute top-0 right-0 w-20 h-20 rounded-bl-[60px] ${color === 'primary' ? 'bg-primary/5' : color === 'emerald' ? 'bg-emerald-50' : color === 'amber' ? 'bg-amber-50' : 'bg-red-50'}`} />
            <CardContent className="pt-5 pb-5">
                <div className="flex items-start justify-between">
                    <div className="space-y-2">
                        <p className="text-sm text-muted-foreground">{title}</p>
                        <p className="font-heading font-bold text-3xl tracking-tight">{value}</p>
                        {subtitle && (
                            <p className="text-xs text-muted-foreground">{subtitle}</p>
                        )}
                    </div>
                    <div className={`w-11 h-11 rounded-xl flex items-center justify-center ${colorMap[color]}`}>
                        <Icon className="w-5 h-5" />
                    </div>
                </div>
                {trend && (
                    <div className="mt-3 flex items-center gap-1 text-xs">
                        <TrendingUp className="w-3 h-3 text-emerald-500" />
                        <span className="text-emerald-600 font-medium">{trend}</span>
                    </div>
                )}
            </CardContent>
            {link && (
                <div className="absolute bottom-2 right-3 opacity-0 group-hover:opacity-100 transition-opacity">
                    <ArrowUpRight className="w-4 h-4 text-muted-foreground" />
                </div>
            )}
        </Card>
    );

    if (link) {
        return <Link to={link}>{content}</Link>;
    }
    return content;
}

export default function AdminOverviewPage() {
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);

    const fetchOverview = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/admin/overview`);
            setData(res.data);
        } catch (error) {
            console.error('Failed to fetch admin overview:', error);
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { fetchOverview(); }, [fetchOverview]);

    if (loading) {
        return (
            <AdminLayout>
                <div className="flex items-center justify-center h-64">
                    <Loader2 className="w-6 h-6 animate-spin text-primary" />
                </div>
            </AdminLayout>
        );
    }

    const users = data?.users || {};
    const orders = data?.orders || {};
    const finance = data?.finance || {};

    return (
        <AdminLayout>
            <div className="space-y-6">
                {/* Page Header */}
                <div>
                    <h1 className="font-heading font-bold text-2xl text-foreground">Dashboard Overview</h1>
                    <p className="text-muted-foreground text-sm mt-1">Monitor platform activity across all services</p>
                </div>

                {/* Top Metrics */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                    <MetricCard
                        title="Total Users"
                        value={users.total?.toLocaleString() || '0'}
                        icon={Users}
                        color="primary"
                        link="/admin/users"
                    />
                    <MetricCard
                        title="Active Orders"
                        value={orders.active?.toLocaleString() || '0'}
                        subtitle={`${orders.total?.toLocaleString() || '0'} total`}
                        icon={ShoppingCart}
                        color="emerald"
                        link="/admin/orders"
                    />
                    <MetricCard
                        title="Revenue (Commissions)"
                        value={`₦${(finance.total_commissions || 0).toLocaleString()}`}
                        icon={Wallet}
                        color="primary"
                        link="/admin/finance"
                    />
                    <MetricCard
                        title="Pending Verifications"
                        value={users.pending_verifications?.toLocaleString() || '0'}
                        icon={ShieldCheck}
                        color="amber"
                        link="/admin/verifications"
                    />
                </div>

                {/* Secondary Metrics */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <MetricCard
                        title="Outstanding Debt"
                        value={`₦${(finance.total_outstanding_debt || 0).toLocaleString()}`}
                        subtitle={`${finance.debt_blocked_users || 0} blocked users`}
                        icon={AlertTriangle}
                        color={finance.total_outstanding_debt > 0 ? 'amber' : 'emerald'}
                    />
                    <MetricCard
                        title="Overdue Settlements"
                        value={finance.overdue_settlements?.toLocaleString() || '0'}
                        icon={Clock}
                        color={finance.overdue_settlements > 0 ? 'red' : 'emerald'}
                        link="/admin/settlements"
                    />
                    <MetricCard
                        title="Total Orders"
                        value={orders.total?.toLocaleString() || '0'}
                        icon={ShoppingCart}
                        color="primary"
                        link="/admin/orders"
                    />
                </div>

                {/* Quick Actions */}
                <Card>
                    <CardContent className="pt-5">
                        <h3 className="font-semibold text-sm mb-4 text-foreground">Quick Actions</h3>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                            <Link
                                to="/admin/verifications"
                                className="flex flex-col items-center gap-2 p-4 rounded-xl border border-border hover:border-primary/30 hover:bg-primary/5 transition-all group"
                            >
                                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center group-hover:bg-primary/20 transition-colors">
                                    <UserCheck className="w-5 h-5 text-primary" />
                                </div>
                                <span className="text-xs font-medium text-center">Review Verifications</span>
                                {users.pending_verifications > 0 && (
                                    <Badge className="bg-primary text-white text-[10px] px-1.5 py-0">{users.pending_verifications}</Badge>
                                )}
                            </Link>
                            <Link
                                to="/admin/settlements"
                                className="flex flex-col items-center gap-2 p-4 rounded-xl border border-border hover:border-primary/30 hover:bg-primary/5 transition-all group"
                            >
                                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center group-hover:bg-primary/20 transition-colors">
                                    <Clock className="w-5 h-5 text-primary" />
                                </div>
                                <span className="text-xs font-medium text-center">Reconcile Settlements</span>
                                {finance.overdue_settlements > 0 && (
                                    <Badge variant="destructive" className="text-[10px] px-1.5 py-0">{finance.overdue_settlements}</Badge>
                                )}
                            </Link>
                            <Link
                                to="/admin/users?role=merchant"
                                className="flex flex-col items-center gap-2 p-4 rounded-xl border border-border hover:border-primary/30 hover:bg-primary/5 transition-all group"
                            >
                                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center group-hover:bg-primary/20 transition-colors">
                                    <Store className="w-5 h-5 text-primary" />
                                </div>
                                <span className="text-xs font-medium text-center">Merchants</span>
                            </Link>
                            <Link
                                to="/admin/users?role=provider"
                                className="flex flex-col items-center gap-2 p-4 rounded-xl border border-border hover:border-primary/30 hover:bg-primary/5 transition-all group"
                            >
                                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center group-hover:bg-primary/20 transition-colors">
                                    <Truck className="w-5 h-5 text-primary" />
                                </div>
                                <span className="text-xs font-medium text-center">Providers</span>
                            </Link>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </AdminLayout>
    );
}
