import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Upload, Download, Loader2, CheckCircle2, XCircle, Send, Eye } from 'lucide-react';
import { toast } from 'sonner';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const CHUNK = 50;   // backend MAX_BULK_ROWS

const COLUMNS = [
    'recipient_name', 'recipient_phone', 'recipient_email', 'delivery_address', 'delivery_city',
    'delivery_state', 'items', 'offered_price', 'vehicle_type', 'external_order_id', 'notes',
];
const TEMPLATE = COLUMNS.join(',') + '\n' +
    'Ada Obi,08031234567,,15 Allen Avenue,Ikeja,Lagos,"2 x Shoes, 1 x Bag",2500,motorcycle,ORD-1001,Call on arrival\n' +
    'Tunde Bello,08097654321,,3 Admiralty Way,Lekki,Lagos,1 x Fridge,9000,van,ORD-1002,\n';

// Minimal CSV / TSV parser (quoted fields, commas inside quotes)
function parseTable(text) {
    const delim = text.includes('\t') ? '\t' : ',';
    const rows = [];
    let row = [], field = '', quoted = false;
    for (let i = 0; i < text.length; i++) {
        const c = text[i];
        if (quoted) {
            if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
            else if (c === '"') quoted = false;
            else field += c;
        } else if (c === '"') quoted = true;
        else if (c === delim) { row.push(field); field = ''; }
        else if (c === '\n' || c === '\r') {
            if (c === '\r' && text[i + 1] === '\n') i++;
            row.push(field); rows.push(row); row = []; field = '';
        } else field += c;
    }
    if (field || row.length) { row.push(field); rows.push(row); }
    return rows.filter((r) => r.some((v) => v.trim() !== ''));
}

function toRows(text) {
    const table = parseTable(text.trim());
    if (table.length < 2) return [];
    const header = table[0].map((h) => h.trim().toLowerCase().replace(/\s+/g, '_'));
    return table.slice(1).map((cells) => {
        const r = {};
        header.forEach((h, i) => {
            if (COLUMNS.includes(h) && cells[i] != null && cells[i].trim() !== '') r[h] = cells[i].trim();
        });
        if (r.offered_price) r.offered_price = Number(String(r.offered_price).replace(/[^\d.]/g, '')) || undefined;
        return r;
    });
}

const naira = (n) => `₦${Number(n || 0).toLocaleString()}`;

export default function BulkDispatchPage() {
    const [text, setText] = useState('');
    const [stores, setStores] = useState([]);
    const [storeId, setStoreId] = useState('');
    const [dispatch, setDispatch] = useState(true);
    const [preview, setPreview] = useState(null);
    const [created, setCreated] = useState(null);
    const [busy, setBusy] = useState(false);

    useEffect(() => {
        axios.get(`${API}/stores`).then((r) => {
            const list = r.data.stores || [];
            setStores(list);
            const dflt = list.find((s) => s.is_default) || list[0];
            if (dflt) setStoreId(dflt.id);
        }).catch(() => {});
    }, []);

    const rows = useMemo(() => toRows(text), [text]);
    const payloadRows = rows.map((r) => ({ ...r, store_id: storeId || undefined }));

    const send = async (dryRun) => {
        const out = { total: 0, ok: 0, failed: 0, total_fees: 0, rows: [] };
        for (let i = 0; i < payloadRows.length; i += CHUNK) {
            const chunk = payloadRows.slice(i, i + CHUNK);
            const res = await axios.post(`${API}/orders/bulk`, { rows: chunk, dry_run: dryRun, dispatch });
            res.data.rows.forEach((r) => out.rows.push({ ...r, row: r.row + i }));
            out.total += res.data.total; out.ok += res.data.ok; out.failed += res.data.failed;
            out.total_fees += res.data.total_fees;
        }
        return out;
    };

    const runPreview = async () => {
        if (!rows.length) { toast.error('Paste rows (with a header line) or upload a CSV first'); return; }
        setBusy(true); setCreated(null);
        try {
            setPreview(await send(true));
        } catch (error) {
            toast.error(apiError(error, 'Preview failed'));
        } finally {
            setBusy(false);
        }
    };

    const runCreate = async () => {
        if (!preview || preview.ok === 0) return;
        if (!window.confirm(`Create ${preview.ok} deliveries${dispatch ? ' and start finding riders' : ''}?`)) return;
        setBusy(true);
        try {
            const result = await send(false);
            setCreated(result);
            setPreview(null);
            toast.success(`${result.ok} deliveries created${result.failed ? `, ${result.failed} failed` : ''}`);
        } catch (error) {
            toast.error(apiError(error, 'Could not create deliveries'));
        } finally {
            setBusy(false);
        }
    };

    const onFile = (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => { setText(String(reader.result || '')); setPreview(null); setCreated(null); };
        reader.readAsText(file);
        e.target.value = '';
    };

    const downloadTemplate = () => {
        const url = URL.createObjectURL(new Blob([TEMPLATE], { type: 'text/csv' }));
        const a = document.createElement('a');
        a.href = url; a.download = 'strapq-bulk-deliveries.csv'; a.click();
        URL.revokeObjectURL(url);
    };

    const result = created || preview;

    return (
        <DashboardLayout>
            <div className="space-y-6" data-testid="bulk-dispatch-page">
                <div className="flex flex-wrap items-center justify-between gap-4">
                    <div>
                        <h1 className="text-2xl font-heading font-bold">Bulk Dispatch</h1>
                        <p className="text-muted-foreground text-sm">Paste orders from a spreadsheet or upload a CSV — we'll price them and find riders.</p>
                    </div>
                    <Button variant="outline" onClick={downloadTemplate}><Download className="w-4 h-4 mr-2" />CSV template</Button>
                </div>

                <Card>
                    <CardHeader>
                        <CardTitle className="text-base">1. Your orders</CardTitle>
                        <CardDescription>
                            First line = column names: {COLUMNS.join(', ')}. Recipient phone (or email) and delivery address/city are required.
                        </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                        <div className="grid gap-4 md:grid-cols-3">
                            <div className="space-y-1 md:col-span-2">
                                <Label>Pickup from</Label>
                                {stores.length ? (
                                    <Select value={storeId} onValueChange={setStoreId}>
                                        <SelectTrigger><SelectValue placeholder="Choose a store" /></SelectTrigger>
                                        <SelectContent>
                                            {stores.map((s) => (
                                                <SelectItem key={s.id} value={s.id}>
                                                    {s.name} — {[s.pickup?.address, s.pickup?.city].filter(Boolean).join(', ')}
                                                </SelectItem>
                                            ))}
                                        </SelectContent>
                                    </Select>
                                ) : (
                                    <p className="text-sm text-muted-foreground">
                                        No stores yet. <Link to="/stores" className="text-primary underline">Add your pickup address</Link> first.
                                    </p>
                                )}
                            </div>
                            <div className="flex items-end gap-3 pb-2">
                                <Switch id="dispatch" checked={dispatch} onCheckedChange={setDispatch} />
                                <Label htmlFor="dispatch">Find riders immediately</Label>
                            </div>
                        </div>
                        <Textarea
                            rows={8}
                            value={text}
                            onChange={(e) => { setText(e.target.value); setPreview(null); setCreated(null); }}
                            placeholder={TEMPLATE}
                            className="font-mono text-xs"
                            data-testid="bulk-input"
                        />
                        <div className="flex flex-wrap items-center gap-3">
                            <label className="inline-flex items-center gap-2 cursor-pointer text-sm text-primary">
                                <Upload className="w-4 h-4" />Upload CSV
                                <input type="file" accept=".csv,text/csv,.tsv,text/plain" className="hidden" onChange={onFile} />
                            </label>
                            <span className="text-sm text-muted-foreground">{rows.length} row(s) detected</span>
                            <div className="ml-auto flex gap-2">
                                <Button variant="outline" onClick={runPreview} disabled={busy || !rows.length || !stores.length} data-testid="bulk-preview-btn">
                                    {busy && !preview ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Eye className="w-4 h-4 mr-2" />}
                                    Preview prices
                                </Button>
                                <Button onClick={runCreate} disabled={busy || !preview || preview.ok === 0} data-testid="bulk-create-btn">
                                    {busy && preview ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Send className="w-4 h-4 mr-2" />}
                                    Create {preview?.ok || ''} {dispatch ? '& find riders' : ''}
                                </Button>
                            </div>
                        </div>
                        {busy && <p className="text-xs text-muted-foreground">Locating addresses can take about a second per new address…</p>}
                    </CardContent>
                </Card>

                {result && (
                    <Card>
                        <CardHeader>
                            <CardTitle className="text-base">{created ? '3. Created' : '2. Preview'}</CardTitle>
                            <CardDescription>
                                {result.ok} ready · {result.failed} need fixing · total delivery fees {naira(result.total_fees)}
                            </CardDescription>
                        </CardHeader>
                        <CardContent className="overflow-x-auto">
                            <Table>
                                <TableHeader>
                                    <TableRow>
                                        <TableHead>Row</TableHead>
                                        <TableHead>Status</TableHead>
                                        <TableHead>Order ref</TableHead>
                                        <TableHead>Delivery to</TableHead>
                                        <TableHead>Fee</TableHead>
                                        <TableHead>{created ? 'Tracking' : 'Details'}</TableHead>
                                    </TableRow>
                                </TableHeader>
                                <TableBody>
                                    {result.rows.map((r) => (
                                        <TableRow key={r.row}>
                                            <TableCell>{r.row}</TableCell>
                                            <TableCell>
                                                {r.ok
                                                    ? <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100"><CheckCircle2 className="w-3 h-3 mr-1" />OK</Badge>
                                                    : <Badge variant="destructive"><XCircle className="w-3 h-3 mr-1" />Error</Badge>}
                                            </TableCell>
                                            <TableCell>{r.external_order_id || '—'}</TableCell>
                                            <TableCell>{r.delivery?.city || rows[r.row - 1]?.delivery_city || '—'}</TableCell>
                                            <TableCell>{r.ok ? naira(r.delivery_fee) : '—'}</TableCell>
                                            <TableCell className="text-sm">
                                                {!r.ok ? <span className="text-destructive">{r.error}</span>
                                                    : created ? (
                                                        <Link to={`/orders/${r.order_id}`} className="text-primary underline">
                                                            {r.tracking_code}{dispatch ? ` · offered to ${r.offered_to}` : ''}
                                                        </Link>
                                                    ) : 'Ready'}
                                            </TableCell>
                                        </TableRow>
                                    ))}
                                </TableBody>
                            </Table>
                        </CardContent>
                    </Card>
                )}
            </div>
        </DashboardLayout>
    );
}

