import { useCallback, useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Loader2, Send, MessageCircle } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const POLL_MS = 4000;
const QUICK = {
    sender: ['Where are you now?', 'Please call me when you arrive', 'The gate code is…'],
    driver: ["I'm at the pickup", "I'm on my way", "I've arrived — please come out"],
    recipient: ["I'm home", 'Please call me when you arrive'],
};

/**
 * Order chat (sender ⇄ driver ⇄ recipient). Polls GET /api/orders/{id}/chat?since=… every 4 s
 * while the tab is visible. Headers (incl. X-Act-As for team members) come from axios defaults.
 */
export function OrderChat({ orderId, role = 'sender', className = '', height = 'h-72' }) {
    const [messages, setMessages] = useState([]);
    const [closedReason, setClosedReason] = useState(null);
    const [text, setText] = useState('');
    const [sending, setSending] = useState(false);
    const [loaded, setLoaded] = useState(false);
    const lastRef = useRef(null);
    const listRef = useRef(null);

    const poll = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/orders/${orderId}/chat`, { params: lastRef.current ? { since: lastRef.current } : {} });
            const fresh = res.data.messages || [];
            setClosedReason(res.data.closed_reason || null);
            if (fresh.length) {
                lastRef.current = fresh[fresh.length - 1].created_at;
                setMessages((prev) => {
                    const seen = new Set(prev.map((m) => m.id));
                    return [...prev, ...fresh.filter((m) => !seen.has(m.id))];
                });
            }
        } catch (e) {
            if (e.response?.status === 403) setClosedReason('You are not part of this order.');
        } finally {
            setLoaded(true);
        }
    }, [orderId]);

    useEffect(() => {
        lastRef.current = null;
        setMessages([]);
        poll();
        const id = setInterval(() => { if (!document.hidden) poll(); }, POLL_MS);
        return () => clearInterval(id);
    }, [poll]);

    useEffect(() => {
        if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
    }, [messages.length]);

    const send = async (body) => {
        const msg = (body ?? text).trim();
        if (!msg) return;
        setSending(true);
        try {
            const res = await axios.post(`${API}/orders/${orderId}/chat`, { message: msg });
            setMessages((prev) => (prev.some((m) => m.id === res.data.id) ? prev : [...prev, res.data]));
            lastRef.current = res.data.created_at;
            setText('');
        } catch (e) {
            const d = e.response?.data?.detail;
            toast.error(typeof d === 'string' ? d : 'Message not sent');
        } finally {
            setSending(false);
        }
    };

    return (
        <div className={`rounded-lg border bg-card flex flex-col ${className}`} data-testid="order-chat">
            <div className="px-3 py-2 border-b flex items-center gap-2 text-sm font-medium">
                <MessageCircle className="w-4 h-4 text-primary" /> Chat
                <span className="text-xs text-muted-foreground font-normal">— with the {role === 'driver' ? 'sender & recipient' : 'driver'}</span>
            </div>
            <div ref={listRef} className={`flex-1 overflow-y-auto p-3 space-y-2 ${height}`}>
                {!loaded ? (
                    <div className="flex justify-center py-6"><Loader2 className="w-5 h-5 animate-spin text-muted-foreground" /></div>
                ) : messages.length === 0 ? (
                    <p className="text-xs text-muted-foreground text-center py-6">No messages yet. Say hello 👋</p>
                ) : messages.map((m) => (
                    m.is_system ? (
                        <p key={m.id} className="text-[11px] text-center text-muted-foreground">{m.message}</p>
                    ) : (
                        <div key={m.id} className={`flex ${m.mine ? 'justify-end' : 'justify-start'}`}>
                            <div className={`max-w-[80%] rounded-2xl px-3 py-1.5 text-sm ${m.mine ? 'bg-primary text-primary-foreground rounded-br-sm' : 'bg-muted rounded-bl-sm'}`}>
                                {!m.mine && <div className="text-[10px] opacity-70 capitalize">{m.sender_name || m.sender_role}</div>}
                                <div className="whitespace-pre-wrap break-words">{m.message}</div>
                                <div className={`text-[10px] mt-0.5 ${m.mine ? 'text-primary-foreground/70' : 'text-muted-foreground'}`}>
                                    {m.created_at ? new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}
                                </div>
                            </div>
                        </div>
                    )
                ))}
            </div>
            {closedReason ? (
                <p className="text-xs text-muted-foreground px-3 py-2 border-t">{closedReason}</p>
            ) : (
                <div className="border-t p-2 space-y-2">
                    <div className="flex gap-1 flex-wrap">
                        {(QUICK[role] || []).map((q) => (
                            <button key={q} type="button" onClick={() => (q.endsWith('…') ? setText(q.replace('…', ' ')) : send(q))}
                                className="text-[11px] rounded-full border px-2 py-0.5 hover:bg-muted" disabled={sending}>{q}</button>
                        ))}
                    </div>
                    <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); send(); }}>
                        <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message…" maxLength={2000} className="h-9" data-testid="chat-input" />
                        <Button type="submit" size="sm" disabled={sending || !text.trim()} data-testid="chat-send">
                            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                        </Button>
                    </form>
                </div>
            )}
        </div>
    );
}

export default OrderChat;

