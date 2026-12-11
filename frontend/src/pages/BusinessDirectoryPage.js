import { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { NIGERIAN_STATES } from '@/lib/nigeria';
import { MERCHANT_TYPES, TRANSPORT_TYPES, STORAGE_TYPES, INTEGRATED_TYPE, businessTypeLabel } from '@/lib/businessTypes';
import { apiError } from '@/lib/apiError';
import { toast } from 'sonner';
import { Search, Building2, Truck, Warehouse, Store, ShieldCheck, Star, MapPin, Loader2, X, ArrowRight } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const CATEGORIES = [
    { value: 'business', label: 'Businesses', icon: Store },
    { value: 'logistics', label: 'Logistics providers', icon: Truck },
    { value: 'storage', label: 'Storage providers', icon: Warehouse },
];
const TYPE_GROUPS = {
    business: MERCHANT_TYPES,
    logistics: [...TRANSPORT_TYPES, INTEGRATED_TYPE],
    storage: [...STORAGE_TYPES, INTEGRATED_TYPE],
};
const CAT_LABEL = { business: 'Business', logistics: 'Logistics', storage: 'Storage' };

/** Rounded, multi-select filter chip */
function Chip({ active, onClick, children, testId }) {
    return (
        <button type="button" onClick={onClick} data-testid={testId} aria-pressed={active}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border text-sm transition-all ${active
                ? 'bg-primary text-primary-foreground border-primary shadow-sm'
                : 'bg-background text-foreground border-border hover:border-primary/50 hover:bg-primary/5'}`}>
            {children}
        </button>
    );
}

const PAGE_SIZE = 20;      // server returns at most 20 per page

/** Find verified businesses, logistics and storage providers to partner with. */
export default function BusinessDirectoryPage() {
    const [q, setQ] = useState('');
    const [cats, setCats] = useState([]);
    const [types, setTypes] = useState([]);
    const [state, setState] = useState('');
    const [data, setData] = useState(null);
    const [loadingMore, setLoadingMore] = useState(false);
    const debounce = useRef(null);
    const reqId = useRef(0);            // ignore responses from an older search

    const toggle = (list, setList, v) => setList(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

    // Type chips follow the chosen categories (all types when no category is picked)
    const typeOptions = Object.values((cats.length ? cats : Object.keys(TYPE_GROUPS))
        .flatMap((c) => TYPE_GROUPS[c])
        .reduce((acc, t) => ({ ...acc, [t.value]: t }), {}));

    useEffect(() => {        // drop type chips that no longer apply
        setTypes((cur) => cur.filter((t) => typeOptions.some((o) => o.value === t)));
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [cats]);

    const params = useCallback((offset = 0) => {
        const p = { limit: PAGE_SIZE, offset };
        if (q.trim()) p.q = q.trim();
        if (cats.length) p.categories = cats.join(',');
        if (types.length) p.business_types = types.join(',');
        if (state) p.state = state;
        return p;
    }, [q, cats, types, state]);

    // First page (20) whenever the search / filters change
    const load = useCallback(async () => {
        const id = ++reqId.current;
        try {
            const res = (await axios.get(`${API}/business/directory`, { params: params(0) })).data;
            if (id === reqId.current) setData(res);
        } catch (err) {
            if (id !== reqId.current) return;
            toast.error(apiError(err, 'Could not search businesses'));
            setData({ results: [], total: 0, has_more: false });
        }
    }, [params]);

    // Next 20, appended
    const loadMore = async () => {
        if (!data?.has_more || loadingMore) return;
        const id = reqId.current;
        setLoadingMore(true);
        try {
            const res = (await axios.get(`${API}/business/directory`, { params: params(data.next_offset) })).data;
            if (id !== reqId.current) return;
            setData((cur) => {
                const seen = new Set(cur.results.map((b) => b.business_slug));
                return { ...res, results: [...cur.results, ...res.results.filter((b) => !seen.has(b.business_slug))] };
            });
        } catch (err) {
            toast.error(apiError(err, 'Could not load more businesses'));
        } finally {
            setLoadingMore(false);
        }
    };

    useEffect(() => {
        clearTimeout(debounce.current);
        debounce.current = setTimeout(load, 300);
        return () => clearTimeout(debounce.current);
    }, [load]);

    const clearAll = () => { setQ(''); setCats([]); setTypes([]); setState(''); };
    const anyFilter = q || cats.length || types.length || state;

    return (
        <DashboardLayout>
            <div className="max-w-5xl mx-auto space-y-6">
                <div>
                    <h1 className="font-heading font-bold text-2xl sm:text-3xl flex items-center gap-2"><Building2 className="w-7 h-7 text-primary" />Find businesses</h1>
                    <p className="text-muted-foreground text-sm mt-1">Verified businesses, logistics and storage providers on strapQ. Open a profile to view details or request a partnership.</p>
                </div>

                <Card className="rounded-sm">
                    <CardContent className="p-4 space-y-4">
                        <div className="flex gap-2">
                            <div className="relative flex-1">
                                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, city or what they do"
                                    className="pl-9 rounded-full" data-testid="directory-search" />
                            </div>
                            <Select value={state || 'any'} onValueChange={(v) => setState(v === 'any' ? '' : v)}>
                                <SelectTrigger className="w-44 rounded-full"><SelectValue placeholder="Any state" /></SelectTrigger>
                                <SelectContent><SelectItem value="any">Any state</SelectItem>{NIGERIAN_STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
                            </Select>
                        </div>

                        <div className="space-y-2">
                            <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">Looking for</p>
                            <div className="flex flex-wrap gap-2">
                                {CATEGORIES.map(({ value, label, icon: Icon }) => (
                                    <Chip key={value} active={cats.includes(value)} onClick={() => toggle(cats, setCats, value)} testId={`cat-${value}`}>
                                        <Icon className="w-3.5 h-3.5" />{label}
                                    </Chip>
                                ))}
                            </div>
                        </div>
                        <div className="space-y-2">
                            <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">Business type</p>
                            <div className="flex flex-wrap gap-2">
                                {typeOptions.map((t) => (
                                    <Chip key={t.value} active={types.includes(t.value)} onClick={() => toggle(types, setTypes, t.value)} testId={`type-${t.value}`}>
                                        {t.label}
                                    </Chip>
                                ))}
                            </div>
                        </div>
                        {anyFilter && (
                            <button type="button" onClick={clearAll} className="text-xs text-primary hover:underline inline-flex items-center gap-1"><X className="w-3 h-3" />Clear all filters</button>
                        )}
                    </CardContent>
                </Card>

                {!data ? (
                    <div className="flex justify-center py-16"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>
                ) : data.results.length === 0 ? (
                    <Card className="rounded-sm"><CardContent className="py-12 text-center space-y-2">
                        <Building2 className="w-12 h-12 mx-auto text-muted-foreground/50" />
                        <h3 className="font-heading font-bold text-lg">No businesses match</h3>
                        <p className="text-sm text-muted-foreground">Try fewer filters or another search.</p>
                    </CardContent></Card>
                ) : (
                    <>
                        <p className="text-sm text-muted-foreground">Showing {data.results.length} of {data.total} result{data.total === 1 ? '' : 's'}</p>
                        <div className="grid sm:grid-cols-2 gap-4">
                            {data.results.map((b) => (
                                <Link key={b.business_slug} to={`/biz/${b.business_slug}`} className="block" data-testid="directory-card">
                                    <Card className="rounded-sm h-full hover:border-primary/40 hover:shadow-md transition-all">
                                        <CardContent className="p-5 space-y-3">
                                            <div className="flex items-start gap-3">
                                                <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center shrink-0 overflow-hidden">
                                                    {b.business_logo_url ? <img src={b.business_logo_url} alt="" className="w-full h-full object-cover" />
                                                        : <span className="font-heading font-bold text-primary text-lg">{(b.business_name || 'B')[0].toUpperCase()}</span>}
                                                </div>
                                                <div className="min-w-0 flex-1">
                                                    <div className="flex items-center gap-1.5">
                                                        <span className="font-heading font-bold truncate">{b.business_name}</span>
                                                        <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" aria-label="Verified" />
                                                        {b.is_you && <Badge variant="outline" className="rounded-full text-[10px]">You</Badge>}
                                                    </div>
                                                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground mt-0.5">
                                                        {b.business_type && <span>{businessTypeLabel(b.business_type)}</span>}
                                                        {(b.business_city || b.business_state) && <span className="inline-flex items-center gap-0.5"><MapPin className="w-3 h-3" />{[b.business_city, b.business_state].filter(Boolean).join(', ')}</span>}
                                                        {b.total_ratings > 0 && <span className="inline-flex items-center gap-0.5"><Star className="w-3 h-3 fill-yellow-400 text-yellow-400" />{Number(b.rating).toFixed(1)}</span>}
                                                    </div>
                                                </div>
                                            </div>
                                            {b.business_description && <p className="text-sm text-muted-foreground line-clamp-2">{b.business_description}</p>}
                                            <div className="flex items-center justify-between">
                                                <div className="flex flex-wrap gap-1.5">{b.categories.map((c) => <Badge key={c} variant="secondary" className="rounded-full text-[11px]">{CAT_LABEL[c]}</Badge>)}</div>
                                                <span className="text-xs text-primary inline-flex items-center gap-1">View profile <ArrowRight className="w-3 h-3" /></span>
                                            </div>
                                        </CardContent>
                                    </Card>
                                </Link>
                            ))}
                        </div>
                    </>
                )}
                {data?.has_more && (
                    <div className="flex justify-center">
                        <Button variant="outline" className="rounded-full" onClick={loadMore} disabled={loadingMore} data-testid="directory-load-more">
                            {loadingMore ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : null}
                            Load {Math.min(PAGE_SIZE, data.total - data.results.length)} more
                        </Button>
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
