import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { cn } from '@/lib/utils';
import {
    Bell, Check, CheckCheck, Loader2, Package, Truck, Wallet, ShieldCheck, Warehouse, Users, LifeBuoy, Settings, MailOpen, Mail,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const PAGE = 30;
const ICONS = {
    jobs: Truck, orders: Package, wallet: Wallet, account: ShieldCheck, storage: Warehouse,
    team: Users, drivers: Users, support: LifeBuoy, admin: Settings, general: Bell,
};
const TABS = [
    { value: 'all', label: 'All' },
    { value: 'unread', label: 'Unread' },
    { value: 'read', label: 'Opened' },
];

function when(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    const s = (Date.now() - d.getTime()) / 1000;
    if (s < 60) return 'just now';
    if (s < 3600) return `${Math.floor(s / 60)} min ago`;
    if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
    return d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

/** Every activity notification — jobs, orders, payments, verification, team, storage, support — opened and not. */
export default function NotificationsPage() {
    const navigate = useNavigate();
    const [tab, setTab] = useState('all');
    const [data, setData] = useState(null);
    const [loadingMore, setLoadingMore] = useState(false);

    const load = useCallback(async (offset = 0) => {
        const res = await axios.get(`${API}/notifications`, { params: { filter: tab, limit: PAGE, offset } });
        return res.data;
    }, [tab]);

    useEffect(() => {
        let alive = true;
        setData(null);
        load(0).then((d) => alive && setData(d)).catch(() => alive && setData({ items: [], unread: 0, total: 0 }));
        return () => { alive = false; };
    }, [load]);

    const more = async () => {
        if (!data?.has_more) return;
        setLoadingMore(true);
        try {
            const d = await load(data.next_offset);
            setData((cur) => ({ ...d, items: [...cur.items, ...d.items] }));
        } finally {
            setLoadingMore(false);
        }
    };

    const setRead = async (n, read) => {
        setData((cur) => ({
            ...cur,
            unread: Math.max(0, (cur.unread || 0) + (read ? -1 : 1)),
            items: cur.items.map((x) => (x.id === n.id ? { ...x, read } : x)),
        }));
        try {
            await axios.post(`${API}/notifications/${read ? 'read' : 'unread'}`, { ids: [n.id] });
        } catch {
            toast.error('Could not update the notification');
        }
    };

    const markAll = async () => {
        try {
            await axios.post(`${API}/notifications/read`, {});
            setData((cur) => ({ ...cur, unread: 0, items: tab === 'unread' ? [] : cur.items.map((x) => ({ ...x, read: true })) }));
        } catch {
            toast.error('Could not mark all as read');
        }
    };

    const open = (n) => {
        if (!n.read) setRead(n, true);
        if (n.link) navigate(n.link);
    };

    return (
        <DashboardLayout>
            <div className="max-w-3xl mx-auto space-y-5">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl flex items-center gap-2"><Bell className="w-7 h-7 text-primary" />Notifications</h1>
                        <p className="text-sm text-muted-foreground mt-1">Everything that happens on your account — deliveries, offers, payments, verification and more.</p>
                    </div>
                    {data?.unread > 0 && (
                        <Button variant="outline" size="sm" className="rounded-full" onClick={markAll} data-testid="notifications-mark-all">
                            <CheckCheck className="w-4 h-4 mr-1.5" />Mark all as read
                        </Button>
                    )}
                </div>

                <div className="flex gap-2" role="tablist">
                    {TABS.map((t) => (
                        <button key={t.value} role="tab" aria-selected={tab === t.value} onClick={() => setTab(t.value)}
                            className={cn('px-4 py-1.5 rounded-full text-sm border transition-all',
                                tab === t.value ? 'bg-primary text-primary-foreground border-primary' : 'bg-background hover:bg-muted')}
                            data-testid={`notifications-tab-${t.value}`}>
                            {t.label}{t.value === 'unread' && data?.unread ? ` (${data.unread})` : ''}
                        </button>
                    ))}
                </div>

                {!data ? (
                    <div className="flex justify-center py-16"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                ) : data.items.length === 0 ? (
                    <Card className="rounded-sm"><CardContent className="py-14 text-center space-y-2">
                        <Bell className="w-10 h-10 mx-auto text-muted-foreground/40" />
                        <p className="font-medium">{tab === 'unread' ? "You're all caught up" : 'No notifications yet'}</p>
                    </CardContent></Card>
                ) : (
                    <Card className="rounded-sm overflow-hidden">
                        {data.items.map((n) => {
                            const Icon = ICONS[n.category] || Bell;
                            return (
                                <div key={n.id} className={cn('flex gap-3 px-4 py-3 border-b last:border-0', !n.read && 'bg-primary/5')} data-testid="notification-row">
                                    <div className={cn('w-9 h-9 rounded-full flex items-center justify-center shrink-0', n.read ? 'bg-muted' : 'bg-primary/10')}>
                                        <Icon className={cn('w-4 h-4', n.read ? 'text-muted-foreground' : 'text-primary')} />
                                    </div>
                                    <button type="button" onClick={() => open(n)} className="flex-1 min-w-0 text-left">
                                        <span className="flex items-center gap-2">
                                            {!n.read && <span className="w-2 h-2 rounded-full bg-primary shrink-0" />}
                                            <span className={cn('text-sm truncate', !n.read && 'font-semibold')}>{n.title}</span>
                                        </span>
                                        {n.body && <span className="block text-sm text-muted-foreground mt-0.5">{n.body}</span>}
                                        <span className="block text-[11px] text-muted-foreground mt-1">{when(n.created_at)}{n.read ? ' · opened' : ''}</span>
                                    </button>
                                    <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" title={n.read ? 'Mark as unread' : 'Mark as read'}
                                        onClick={() => setRead(n, !n.read)}>
                                        {n.read ? <Mail className="w-4 h-4 text-muted-foreground" /> : <MailOpen className="w-4 h-4 text-primary" />}
                                    </Button>
                                </div>
                            );
                        })}
                    </Card>
                )}
                {data?.has_more && (
                    <div className="flex justify-center">
                        <Button variant="outline" className="rounded-full" onClick={more} disabled={loadingMore}>
                            {loadingMore ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Check className="w-4 h-4 mr-2" />}Load more
                        </Button>
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
