import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import {
    Table, TableBody, TableCell, TableHead,
    TableHeader, TableRow
} from '@/components/ui/table';
import {
    Users, Search, ChevronLeft, ChevronRight,
    Loader2, ShieldCheck, ShieldAlert, Eye,
    Wallet, AlertTriangle, Filter
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_BADGES = {
    verified: { label: 'Verified', variant: 'default', className: 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100' },
    under_review: { label: 'Under Review', variant: 'default', className: 'bg-amber-100 text-amber-700 hover:bg-amber-100' },
    rejected: { label: 'Rejected', variant: 'default', className: 'bg-red-100 text-red-700 hover:bg-red-100' },
    pending: { label: 'Pending', variant: 'default', className: 'bg-slate-100 text-slate-600 hover:bg-slate-100' },
};

const ROLE_BADGES = {
    merchant: { label: 'Merchant', className: 'bg-primary/10 text-primary hover:bg-primary/10' },
    provider: { label: 'Provider', className: 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100' },
    driver: { label: 'Driver', className: 'bg-amber-100 text-amber-700 hover:bg-amber-100' },
    basic: { label: 'Personal sender', className: 'bg-slate-100 text-slate-600 hover:bg-slate-100' },
    admin: { label: 'Admin', className: 'bg-purple-100 text-purple-700 hover:bg-purple-100' },
};

export default function AdminUsersPage() {
    const [users, setUsers] = useState([]);
    const [loading, setLoading] = useState(true);
    const [page, setPage] = useState(1);
    const [search, setSearch] = useState('');
    const [verificationFilter, setVerificationFilter] = useState('');
    const [selectedUser, setSelectedUser] = useState(null);

    const fetchUsers = useCallback(async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams({ page, limit: 20 });
            if (verificationFilter) params.set('verification_status', verificationFilter);
            const res = await axios.get(`${API}/admin/users?${params}`);
            setUsers(res.data.users || []);
        } catch (error) {
            console.error('Failed to fetch users:', error);
        } finally {
            setLoading(false);
        }
    }, [page, verificationFilter]);

    useEffect(() => { fetchUsers(); }, [fetchUsers]);

    const filteredUsers = search
        ? users.filter(u =>
            u.full_name?.toLowerCase().includes(search.toLowerCase()) ||
            u.email?.toLowerCase().includes(search.toLowerCase()) ||
            u.phone?.includes(search)
        )
        : users;

    return (
        <AdminLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl text-foreground flex items-center gap-2">
                            <Users className="w-6 h-6 text-primary" />
                            Users Management
                        </h1>
                        <p className="text-muted-foreground text-sm mt-1">View and manage all platform users</p>
                    </div>
                </div>

                {/* Filters */}
                <Card>
                    <CardContent className="pt-4 pb-4">
                        <div className="flex flex-col sm:flex-row gap-3">
                            <div className="relative flex-1">
                                <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                                <Input
                                    placeholder="Search by name, email, or phone..."
                                    value={search}
                                    onChange={(e) => setSearch(e.target.value)}
                                    className="pl-9 h-10 rounded-lg"
                                />
                            </div>
                            <div className="flex gap-2 flex-wrap">
                                {['', 'verified', 'under_review', 'rejected', 'pending'].map(f => (
                                    <Button
                                        key={f}
                                        variant={verificationFilter === f ? 'default' : 'outline'}
                                        size="sm"
                                        onClick={() => { setVerificationFilter(f); setPage(1); }}
                                        className={verificationFilter === f ? 'bg-primary text-white' : ''}
                                    >
                                        {f === '' ? 'All' : STATUS_BADGES[f]?.label || f}
                                    </Button>
                                ))}
                            </div>
                        </div>
                    </CardContent>
                </Card>

                {/* Users Table */}
                <Card>
                    <CardContent className="pt-0 px-0">
                        {loading ? (
                            <div className="flex items-center justify-center py-16">
                                <Loader2 className="w-6 h-6 animate-spin text-primary" />
                            </div>
                        ) : filteredUsers.length === 0 ? (
                            <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
                                <Users className="w-10 h-10 mb-3 opacity-30" />
                                <p>No users found</p>
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <Table>
                                    <TableHeader>
                                        <TableRow className="bg-muted/30">
                                            <TableHead className="font-semibold">User</TableHead>
                                            <TableHead className="font-semibold">Role</TableHead>
                                            <TableHead className="font-semibold">Verification</TableHead>
                                            <TableHead className="font-semibold text-right">Wallet</TableHead>
                                            <TableHead className="font-semibold text-right">Debt</TableHead>
                                            <TableHead className="font-semibold">DVA</TableHead>
                                            <TableHead className="font-semibold">Joined</TableHead>
                                            <TableHead className="font-semibold text-center">Actions</TableHead>
                                        </TableRow>
                                    </TableHeader>
                                    <TableBody>
                                        {filteredUsers.map((u) => {
                                            const status = STATUS_BADGES[u.verification_status] || STATUS_BADGES.pending;
                                            const role = ROLE_BADGES[u.active_role] || ROLE_BADGES.basic;
                                            return (
                                                <TableRow key={u.id} className="hover:bg-muted/20">
                                                    <TableCell>
                                                        <div>
                                                            <p className="font-medium text-sm">{u.full_name}</p>
                                                            <p className="text-xs text-muted-foreground">{u.email}</p>
                                                            {u.business_name && (
                                                                <p className="text-xs text-muted-foreground">{u.business_name}</p>
                                                            )}
                                                        </div>
                                                    </TableCell>
                                                    <TableCell>
                                                        <Badge className={role.className}>{role.label}</Badge>
                                                    </TableCell>
                                                    <TableCell>
                                                        <Badge className={status.className}>{status.label}</Badge>
                                                    </TableCell>
                                                    <TableCell className="text-right font-mono text-sm">
                                                        ₦{(u.wallet_balance || 0).toLocaleString()}
                                                    </TableCell>
                                                    <TableCell className="text-right">
                                                        {u.current_debt > 0 ? (
                                                            <span className="text-amber-600 font-mono text-sm flex items-center justify-end gap-1">
                                                                <AlertTriangle className="w-3 h-3" />
                                                                ₦{u.current_debt.toLocaleString()}
                                                            </span>
                                                        ) : (
                                                            <span className="text-emerald-600 text-sm">—</span>
                                                        )}
                                                    </TableCell>
                                                    <TableCell>
                                                        {u.dva_account_number ? (
                                                            <span className="font-mono text-xs">{u.dva_account_number}</span>
                                                        ) : (
                                                            <span className="text-xs text-muted-foreground">—</span>
                                                        )}
                                                    </TableCell>
                                                    <TableCell className="text-xs text-muted-foreground">
                                                        {u.created_at ? new Date(u.created_at).toLocaleDateString() : '—'}
                                                    </TableCell>
                                                    <TableCell className="text-center">
                                                        <Button
                                                            variant="ghost"
                                                            size="sm"
                                                            onClick={() => setSelectedUser(selectedUser?.id === u.id ? null : u)}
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
                                Page {page} &bull; {filteredUsers.length} users
                            </p>
                            <div className="flex gap-2">
                                <Button
                                    variant="outline"
                                    size="sm"
                                    onClick={() => setPage(p => Math.max(1, p - 1))}
                                    disabled={page === 1}
                                >
                                    <ChevronLeft className="w-4 h-4" />
                                </Button>
                                <Button
                                    variant="outline"
                                    size="sm"
                                    onClick={() => setPage(p => p + 1)}
                                    disabled={filteredUsers.length < 20}
                                >
                                    <ChevronRight className="w-4 h-4" />
                                </Button>
                            </div>
                        </div>
                    </CardContent>
                </Card>

                {/* User Detail Panel */}
                {selectedUser && (
                    <Card className="border-primary/20">
                        <CardHeader className="pb-3">
                            <CardTitle className="text-base flex items-center justify-between">
                                <span className="flex items-center gap-2">
                                    <Eye className="w-5 h-5 text-primary" />
                                    User Details — {selectedUser.full_name}
                                </span>
                                <Button variant="ghost" size="sm" onClick={() => setSelectedUser(null)}>×</Button>
                            </CardTitle>
                        </CardHeader>
                        <CardContent>
                            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                                {[
                                    { label: 'Email', value: selectedUser.email },
                                    { label: 'Phone', value: selectedUser.phone || '—' },
                                    { label: 'Role', value: selectedUser.active_role },
                                    { label: 'Business', value: selectedUser.business_name || '—' },
                                    { label: 'Wallet', value: `₦${(selectedUser.wallet_balance || 0).toLocaleString()}` },
                                    { label: 'Debt', value: `₦${(selectedUser.current_debt || 0).toLocaleString()}` },
                                    { label: 'DVA', value: selectedUser.dva_account_number || '—' },
                                    { label: 'Trust Tier', value: selectedUser.trust_tier || '—' },
                                    { label: 'Rating', value: selectedUser.rating ? `${selectedUser.rating}/5` : '—' },
                                    { label: 'Blocked', value: selectedUser.debt_blocked ? 'Yes' : 'No' },
                                    { label: 'Verification', value: selectedUser.verification_status },
                                    { label: 'Joined', value: selectedUser.created_at ? new Date(selectedUser.created_at).toLocaleDateString() : '—' },
                                ].map(item => (
                                    <div key={item.label} className="bg-muted/50 rounded-lg p-3">
                                        <p className="text-xs text-muted-foreground">{item.label}</p>
                                        <p className="font-medium text-sm mt-0.5">{item.value}</p>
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
