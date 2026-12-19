import { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Bell, BellRing, Check } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { cn } from '@/lib/utils';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const POLL_MS = 30000;
// Mobile + desktop bells are both mounted (one CSS-hidden); only the visible one polls
const isShown = (el) => !document.hidden && !!el && el.offsetParent !== null;

function timeAgo(iso) {
    if (!iso) return '';
    const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
    if (s < 60) return 'just now';
    if (s < 3600) return `${Math.floor(s / 60)}m`;
    if (s < 86400) return `${Math.floor(s / 3600)}h`;
    return `${Math.floor(s / 86400)}d`;
}

/**
 * In-app inbox. Every backend notify_user() lands here; web push stays an optional toggle in the footer.
 */
export function NotificationBell({ size = 'md', push }) {
    const navigate = useNavigate();
    const [open, setOpen] = useState(false);
    const [items, setItems] = useState([]);
    const [unread, setUnread] = useState(0);
    const triggerRef = useRef(null);

    const load = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/notifications?limit=20`);
            setItems(res.data.items || []);
            setUnread(res.data.unread || 0);
        } catch {
            // inbox is non-critical
        }
    }, []);

    useEffect(() => {
        if (isShown(triggerRef.current)) load();
        const t = setInterval(() => { if (isShown(triggerRef.current)) load(); }, POLL_MS);
        return () => clearInterval(t);
    }, [load]);

    useEffect(() => { if (open) load(); }, [open, load]);

    const markAll = async () => {
        setUnread(0);
        setItems((xs) => xs.map((n) => ({ ...n, read: true })));
        try { await axios.post(`${API}/notifications/read`, {}); } catch { /* ignore */ }
    };

    const openItem = async (n) => {
        setOpen(false);
        if (!n.read) {
            setUnread((u) => Math.max(0, u - 1));
            setItems((xs) => xs.map((x) => (x.id === n.id ? { ...x, read: true } : x)));
            axios.post(`${API}/notifications/read`, { ids: [n.id] }).catch(() => {});
        }
        if (n.link) navigate(n.link);
    };

    const iconCls = size === 'sm' ? 'w-4 h-4' : 'w-5 h-5';

    return (
        <Popover open={open} onOpenChange={setOpen}>
            <PopoverTrigger asChild>
                <Button ref={triggerRef} variant="ghost" size="icon" className={cn('relative', size === 'sm' && 'h-8 w-8')}
                    title="Notifications" data-testid={`notification-bell-${size}`}>
                    {unread > 0 ? <BellRing className={cn(iconCls, 'text-primary')} /> : <Bell className={cn(iconCls, 'text-muted-foreground')} />}
                    {unread > 0 && (
                        <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center animate-in zoom-in">
                            {unread > 9 ? '9+' : unread}
                        </span>
                    )}
                </Button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-80 p-0">
                <div className="flex items-center justify-between px-4 py-3 border-b">
                    <p className="font-semibold text-sm">Notifications</p>
                    {unread > 0 && (
                        <button onClick={markAll} className="text-xs text-primary hover:underline flex items-center gap-1" data-testid="mark-all-read">
                            <Check className="w-3 h-3" /> Mark all read
                        </button>
                    )}
                </div>
                <div className="max-h-96 overflow-y-auto">
                    {items.length === 0 ? (
                        <div className="text-center py-10 text-sm text-muted-foreground">
                            <Bell className="w-8 h-8 mx-auto mb-2 opacity-30" />
                            You're all caught up
                        </div>
                    ) : items.map((n) => (
                        <button key={n.id} onClick={() => openItem(n)}
                            className={cn('w-full text-left px-4 py-3 border-b last:border-0 hover:bg-muted/60 transition-colors flex gap-3',
                                !n.read && 'bg-primary/5')}>
                            <span className={cn('mt-1.5 w-2 h-2 rounded-full shrink-0', n.read ? 'bg-transparent' : 'bg-primary')} />
                            <span className="min-w-0 flex-1">
                                <span className="flex justify-between gap-2">
                                    <span className={cn('text-sm truncate', !n.read && 'font-semibold')}>{n.title}</span>
                                    <span className="text-[11px] text-muted-foreground shrink-0">{timeAgo(n.created_at)}</span>
                                </span>
                                {n.body && <span className="block text-xs text-muted-foreground line-clamp-2 mt-0.5">{n.body}</span>}
                            </span>
                        </button>
                    ))}
                </div>
                <button type="button" onClick={() => { setOpen(false); navigate('/notifications'); }}
                    className="w-full px-4 py-2.5 border-t text-xs font-medium text-primary hover:bg-muted/60 text-center"
                    data-testid="notifications-view-all">
                    View all notifications
                </button>
                {push?.supported && (
                    <div className="px-4 py-2.5 border-t flex items-center justify-between text-xs">
                        <span className="text-muted-foreground">Phone alerts</span>
                        <button onClick={push.toggle} disabled={push.loading}
                            className={cn('px-2 py-1 rounded-md font-medium', push.subscribed ? 'text-emerald-700 bg-emerald-50' : 'text-primary hover:bg-primary/5')}
                            data-testid="push-toggle">
                            {push.subscribed ? 'On' : 'Turn on'}
                        </button>
                    </div>
                )}
            </PopoverContent>
        </Popover>
    );
}
