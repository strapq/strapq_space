import { useState } from 'react';
import axios from 'axios';
import { Link } from 'react-router-dom';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
    Sparkles, Plus, X, Loader2, ShieldCheck, Snowflake, Zap, Star, ArrowRight,
    Lightbulb, Wallet, Timer, BadgeCheck, MapPin, Link2, CheckCircle2, Clock,
} from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';
import { NIGERIAN_STATES, statesSummary } from '@/lib/nigeria';
import { cn } from '@/lib/utils';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const PRIORITIES = [
    { id: 'cost', label: 'Lowest cost', icon: Wallet },
    { id: 'speed', label: 'Fastest', icon: Timer },
    { id: 'cold_chain', label: 'Cold chain', icon: Snowflake },
    { id: 'reliability', label: 'Most reliable', icon: BadgeCheck },
];
const VOLUMES = ['1-50/month', '50-200/month', '200-1000/month', '1000+/month'];
const INDUSTRIES = ['ecommerce', 'fmcg', 'agriculture', 'pharma', 'retail', 'manufacturing', 'other'];
const PLACES = [...NIGERIAN_STATES, 'Ikeja', 'Lekki', 'Yaba', 'Ibadan', 'Abeokuta', 'Port Harcourt', 'Kano', 'Abuja', 'Benin City', 'Enugu'];
const TIER_STYLE = {
    diamond: 'bg-violet-100 text-violet-800', platinum: 'bg-sky-100 text-sky-800', gold: 'bg-amber-100 text-amber-800',
    silver: 'bg-slate-100 text-slate-700', bronze: 'bg-orange-100 text-orange-800', copper: 'bg-orange-50 text-orange-700',
    newbie: 'bg-muted text-muted-foreground',
};

function ScoreRing({ value }) {
    const r = 20, c = 2 * Math.PI * r, off = c - (value / 100) * c;
    const color = value >= 75 ? '#059669' : value >= 55 ? '#0952b5' : '#f59e0b';
    return (
        <div className="relative w-14 h-14 shrink-0" title="Strategic match score">
            <svg viewBox="0 0 48 48" className="w-14 h-14 -rotate-90">
                <circle cx="24" cy="24" r={r} fill="none" stroke="currentColor" className="text-muted" strokeWidth="4" />
                <circle cx="24" cy="24" r={r} fill="none" stroke={color} strokeWidth="4" strokeLinecap="round"
                    strokeDasharray={c} strokeDashoffset={off} style={{ transition: 'stroke-dashoffset 700ms ease' }} />
            </svg>
            <span className="absolute inset-0 flex items-center justify-center text-sm font-bold">{value}%</span>
        </div>
    );
}

/** AI Strategic Logistics Advisor — ranks carriers for your routes and priority. */
export function PartnerAdvisor({ open, onOpenChange, onConnected }) {
    const { user } = useAuth();
    const [corridors, setCorridors] = useState([{ from: user?.business_state || '', to: '' }]);
    const [priority, setPriority] = useState('reliability');
    const [volume, setVolume] = useState(user?.annual_shipment_volume || '');
    const [industry, setIndustry] = useState(user?.industry_vertical || '');
    const [loading, setLoading] = useState(false);
    const [result, setResult] = useState(null);
    const [connecting, setConnecting] = useState(null);

    const setCorridor = (i, key, val) => setCorridors((cs) => cs.map((c, j) => (j === i ? { ...c, [key]: val } : c)));

    const run = async () => {
        const valid = corridors.filter((c) => c.from.trim() && c.to.trim());
        setLoading(true);
        try {
            const res = await axios.post(`${API}/ai/partner-advisor`, {
                corridors: valid, priority, industry: industry || null, monthly_volume: volume || null,
            });
            setResult(res.data);
        } catch (e) {
            toast.error(e.response?.data?.detail || 'Advisor is unavailable right now');
        } finally {
            setLoading(false);
        }
    };

    const connect = async (r) => {
        setConnecting(r.partner_id);
        try {
            await axios.post(`${API}/logistics-partners/${r.partner_id}/connect`);
            toast.success(`Request sent to ${r.business_name}`);
            setResult((res) => ({
                ...res,
                recommendations: res.recommendations.map((x) => (x.partner_id === r.partner_id ? { ...x, connection: 'pending' } : x)),
            }));
            onConnected?.();
        } catch (e) {
            toast.error(e.response?.data?.detail || 'Could not send request');
        } finally {
            setConnecting(null);
        }
    };

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle className="flex items-center gap-2">
                        <span className="w-8 h-8 rounded-full bg-gradient-to-br from-violet-500 to-[#0952b5] text-white flex items-center justify-center">
                            <Sparkles className="w-4 h-4" />
                        </span>
                        Partner Advisor
                    </DialogTitle>
                    <DialogDescription>Tell us your routes and what matters most. We'll rank carriers that fit.</DialogDescription>
                </DialogHeader>

                {/* Inputs */}
                <div className="space-y-4">
                    <div>
                        <p className="text-xs font-medium mb-2">Main routes</p>
                        <datalist id="advisor-places">{PLACES.map((p) => <option key={p} value={p} />)}</datalist>
                        <div className="space-y-2">
                            {corridors.map((c, i) => (
                                <div key={i} className="flex items-center gap-2">
                                    <Input list="advisor-places" placeholder="From (city or state)" value={c.from}
                                        onChange={(e) => setCorridor(i, 'from', e.target.value)} className="h-9" />
                                    <ArrowRight className="w-4 h-4 text-muted-foreground shrink-0" />
                                    <Input list="advisor-places" placeholder="To" value={c.to}
                                        onChange={(e) => setCorridor(i, 'to', e.target.value)} className="h-9" />
                                    {corridors.length > 1 && (
                                        <button onClick={() => setCorridors((cs) => cs.filter((_, j) => j !== i))}
                                            className="p-1 rounded hover:bg-muted" aria-label="Remove route">
                                            <X className="w-4 h-4" />
                                        </button>
                                    )}
                                </div>
                            ))}
                        </div>
                        {corridors.length < 3 && (
                            <button onClick={() => setCorridors((cs) => [...cs, { from: '', to: '' }])}
                                className="mt-2 text-xs text-primary flex items-center gap-1 hover:underline">
                                <Plus className="w-3 h-3" /> Add route
                            </button>
                        )}
                    </div>

                    <div>
                        <p className="text-xs font-medium mb-2">What matters most?</p>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                            {PRIORITIES.map(({ id, label, icon: Icon }) => (
                                <button key={id} onClick={() => setPriority(id)}
                                    className={cn('rounded-lg border px-3 py-2 text-sm flex items-center gap-2 transition-all',
                                        priority === id ? 'border-primary bg-primary/5 text-primary shadow-sm scale-[1.02]' : 'hover:bg-muted')}>
                                    <Icon className="w-4 h-4" /> {label}
                                </button>
                            ))}
                        </div>
                    </div>

                    <div className="grid sm:grid-cols-2 gap-4">
                        <div>
                            <p className="text-xs font-medium mb-2">Monthly shipments</p>
                            <div className="flex flex-wrap gap-1.5">
                                {VOLUMES.map((v) => (
                                    <button key={v} onClick={() => setVolume(volume === v ? '' : v)}
                                        className={cn('px-2.5 py-1 rounded-full border text-xs', volume === v ? 'bg-primary text-primary-foreground border-primary' : 'hover:bg-muted')}>
                                        {v.replace('/month', '')}
                                    </button>
                                ))}
                            </div>
                        </div>
                        <div>
                            <p className="text-xs font-medium mb-2">Industry</p>
                            <div className="flex flex-wrap gap-1.5">
                                {INDUSTRIES.map((v) => (
                                    <button key={v} onClick={() => setIndustry(industry === v ? '' : v)}
                                        className={cn('px-2.5 py-1 rounded-full border text-xs capitalize', industry === v ? 'bg-primary text-primary-foreground border-primary' : 'hover:bg-muted')}>
                                        {v}
                                    </button>
                                ))}
                            </div>
                        </div>
                    </div>

                    <Button onClick={run} disabled={loading} className="w-full bg-gradient-to-r from-violet-600 to-[#0952b5] hover:opacity-95" data-testid="advisor-run">
                        {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Sparkles className="w-4 h-4 mr-2" /> Find my best partners</>}
                    </Button>
                </div>

                {/* Results */}
                {result && (
                    <div className="space-y-3 pt-2 animate-in fade-in slide-in-from-bottom-2">
                        {result.summary && <p className="text-sm text-muted-foreground">{result.summary}</p>}
                        {result.recommendations.length === 0 ? (
                            <div className="text-center py-8 text-sm text-muted-foreground border rounded-lg border-dashed">
                                No carriers serve these routes yet. Try a state instead of a city, or fewer routes.
                            </div>
                        ) : result.recommendations.map((r, idx) => (
                            <div key={r.partner_id} className={cn('rounded-xl border p-4 transition-shadow hover:shadow-md', idx === 0 && 'border-primary/40 bg-primary/[0.03]')}>
                                <div className="flex gap-3">
                                    <ScoreRing value={r.match_score} />
                                    <div className="flex-1 min-w-0">
                                        <div className="flex flex-wrap items-center gap-1.5">
                                            {idx === 0 && <Badge className="bg-primary text-[10px]">Best match</Badge>}
                                            {r.slug ? (
                                                <Link to={`/biz/${r.slug}`} className="font-semibold hover:underline truncate">{r.business_name}</Link>
                                            ) : <span className="font-semibold truncate">{r.business_name}</span>}
                                            {r.is_verified && <ShieldCheck className="w-4 h-4 text-emerald-600" title="Verified carrier" />}
                                            <span className={cn('px-1.5 py-0.5 rounded text-[10px] font-medium capitalize', TIER_STYLE[r.trust_tier] || TIER_STYLE.newbie)}>{r.trust_tier}</span>
                                        </div>
                                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground mt-1">
                                            {r.rating > 0 && <span className="flex items-center gap-0.5"><Star className="w-3 h-3 fill-amber-400 text-amber-400" />{r.rating.toFixed(1)} · {r.completed_jobs} jobs</span>}
                                            {r.coverage_states?.length > 0 && <span className="flex items-center gap-0.5"><MapPin className="w-3 h-3" />{statesSummary(r.coverage_states)}</span>}
                                            {r.price_estimate && <span className="font-medium text-foreground">≈ ₦{Math.round(r.price_estimate).toLocaleString()}</span>}
                                        </div>
                                        <div className="flex flex-wrap gap-1 mt-2">
                                            {r.speed_tags?.map((t) => <Badge key={t} variant="outline" className="text-[10px]"><Zap className="w-2.5 h-2.5 mr-0.5" />{t}</Badge>)}
                                            {r.cold_chain && <Badge variant="outline" className="text-[10px] border-sky-300 text-sky-700"><Snowflake className="w-2.5 h-2.5 mr-0.5" />Cold chain</Badge>}
                                            {Object.entries(r.fleet || {}).slice(0, 4).map(([k, v]) => (
                                                <Badge key={k} variant="secondary" className="text-[10px] capitalize">{v} × {k.replace('_', ' ')}</Badge>
                                            ))}
                                        </div>
                                        <ul className="mt-2 space-y-0.5">
                                            {(r.rationale ? [r.rationale] : r.reasons).map((why) => (
                                                <li key={why} className="text-xs flex gap-1.5"><CheckCircle2 className="w-3 h-3 text-emerald-600 shrink-0 mt-0.5" />{why}</li>
                                            ))}
                                        </ul>
                                    </div>
                                    <div className="shrink-0 self-center">
                                        {r.connection === 'approved' ? (
                                            <Badge className="bg-emerald-100 text-emerald-800"><CheckCircle2 className="w-3 h-3 mr-1" />Connected</Badge>
                                        ) : r.connection === 'pending' ? (
                                            <Badge variant="outline"><Clock className="w-3 h-3 mr-1" />Requested</Badge>
                                        ) : (
                                            <Button size="sm" onClick={() => connect(r)} disabled={connecting === r.partner_id}>
                                                {connecting === r.partner_id ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Link2 className="w-3 h-3 mr-1" />Connect</>}
                                            </Button>
                                        )}
                                    </div>
                                </div>
                            </div>
                        ))}

                        {result.tips?.length > 0 && (
                            <div className="rounded-xl bg-amber-50 border border-amber-200 p-4">
                                <p className="text-sm font-medium flex items-center gap-1.5 mb-2"><Lightbulb className="w-4 h-4 text-amber-600" /> Negotiation tips</p>
                                <ul className="space-y-1">
                                    {result.tips.map((t) => <li key={t} className="text-xs text-amber-900">• {t}</li>)}
                                </ul>
                            </div>
                        )}
                        <p className="text-[11px] text-muted-foreground text-center">
                            {result.ai_powered ? 'Ranked by strapQ, explained by AI' : 'Ranked by coverage, your priority, trust and fleet'} · {result.total_considered} carriers checked
                        </p>
                    </div>
                )}
            </DialogContent>
        </Dialog>
    );
}
