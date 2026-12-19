import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { ItemPhotoInput } from '@/components/orders/ItemPhotoInput';
import { Plus, Pencil, Trash2, Check, X, Snowflake, Package } from 'lucide-react';

const EMPTY = { name: '', quantity: 1, unit: 'bag', requires_refrigeration: false, image_url: null };

// "bag" → "bags", "box" → "boxes", "kg"/"litre"… stay as-is when they are measures
const NO_PLURAL = new Set(['kg', 'g', 'lb', 'metric tonne (MT)', 'cubic metre (m³)', 'fluid ounce (fl oz)', 'millilitre (ml)']);
export function pluralUnit(unit, qty) {
    const u = (unit || '').trim();
    if (!u || Number(qty) === 1 || NO_PLURAL.has(u) || /\)$/.test(u)) return u;
    if (/(s|x|z|ch|sh)$/i.test(u)) return `${u}es`;
    if (/[^aeiou]y$/i.test(u)) return `${u.slice(0, -1)}ies`;
    return `${u}s`;
}

/** "200 bags of 50kg Tomato Jos Rice" — what the driver will read. */
export function describeItem(item) {
    const qty = Number(item.quantity) || 0;
    const name = (item.name || '').trim();
    if (!name) return '';
    const unit = pluralUnit(item.unit, qty);
    return unit ? `${qty} ${unit} of ${name}` : `${qty} × ${name}`;
}

/**
 * Item composer + list: type the item once (name, quantity, unit, optional photo, cold), see the
 * sentence the driver will read ("200 bags of 50kg Tomato Jos Rice"), add it to the list, and
 * edit / remove any line before sending.
 */
export function ItemsBuilder({ items, onChange, onDraft, UnitSelect }) {
    const filled = (items || []).filter((i) => (i.name || '').trim());
    const [draft, setDraft] = useState(EMPTY);
    const [editing, setEditing] = useState(null);     // index being edited, or null

    // Tell the page about a typed-but-not-added item (so "Make delivery" can remind the sender)
    useEffect(() => {
        onDraft?.(editing == null ? (draft.name || '').trim() : '');
    }, [draft.name, editing, onDraft]);

    const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }));
    const valid = (draft.name || '').trim() && Number(draft.quantity) > 0 && (draft.unit || '').trim();

    const save = () => {
        if (!valid) return;
        const clean = { ...draft, name: draft.name.trim(), quantity: Number(draft.quantity) };
        const next = editing == null ? [...filled, clean] : filled.map((it, i) => (i === editing ? clean : it));
        onChange(next);
        setDraft(EMPTY);
        setEditing(null);
    };
    const edit = (i) => { setDraft({ ...EMPTY, ...filled[i] }); setEditing(i); };
    const remove = (i) => {
        onChange(filled.filter((_, j) => j !== i));
        if (editing === i) { setDraft(EMPTY); setEditing(null); }
    };
    const cancel = () => { setDraft(EMPTY); setEditing(null); };

    const preview = describeItem(draft);

    return (
        <div className="space-y-4" data-testid="items-builder">
            {/* Composer */}
            <div className="rounded-md border p-3 space-y-3 bg-muted/20">
                <div className="grid grid-cols-1 sm:grid-cols-[1fr_6rem_10rem] gap-3">
                    <div className="space-y-1">
                        <Label>What are you sending?</Label>
                        <Input placeholder="e.g. 50kg Tomato Jos Rice" value={draft.name} onChange={(e) => set('name', e.target.value)}
                            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); save(); } }}
                            className="rounded-sm bg-background" maxLength={120} data-testid="item-name" />
                    </div>
                    <div className="space-y-1">
                        <Label>Quantity</Label>
                        <Input type="number" min="1" inputMode="numeric" value={draft.quantity}
                            onChange={(e) => set('quantity', Math.max(0, parseInt(e.target.value, 10) || 0))}
                            className="rounded-sm bg-background" data-testid="item-qty" />
                    </div>
                    <div className="space-y-1">
                        <Label>Unit</Label>
                        <UnitSelect value={draft.unit} onChange={(v) => set('unit', v)} />
                    </div>
                </div>
                <div className="flex flex-wrap items-center gap-3">
                    <ItemPhotoInput value={draft.image_url} onChange={(url) => set('image_url', url || null)} testId="item-photo" />
                    <label className="flex items-center gap-1.5 text-xs cursor-pointer">
                        <input type="checkbox" checked={!!draft.requires_refrigeration} onChange={(e) => set('requires_refrigeration', e.target.checked)} className="rounded" />
                        Needs cold storage
                    </label>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-sm bg-background border border-dashed px-3 py-2">
                    <p className="text-sm" data-testid="item-preview">
                        {preview ? <>Driver sees: <b>{preview}</b>{draft.requires_refrigeration ? ' · cold' : ''}</> : <span className="text-muted-foreground">Type the item to see how it reads</span>}
                    </p>
                    <div className="flex gap-2">
                        {editing != null && <Button type="button" variant="ghost" size="sm" onClick={cancel} className="h-8"><X className="w-4 h-4 mr-1" />Cancel</Button>}
                        <Button type="button" size="sm" onClick={save} disabled={!valid} className="h-8 rounded-sm" data-testid="add-item-btn">
                            {editing != null ? <><Check className="w-4 h-4 mr-1" />Save changes</> : <><Plus className="w-4 h-4 mr-1" />Add to list</>}
                        </Button>
                    </div>
                </div>
            </div>

            {/* List */}
            <div className="space-y-2">
                <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">Your items ({filled.length})</p>
                {filled.length === 0 ? (
                    <p className="text-sm text-muted-foreground flex items-center gap-2"><Package className="w-4 h-4" />No items yet — add at least one above.</p>
                ) : filled.map((it, i) => (
                    <div key={i} className={`flex items-center gap-3 rounded-sm border px-3 py-2 ${editing === i ? 'border-primary bg-primary/5' : ''}`} data-testid="item-row">
                        {it.image_url ? <img src={it.image_url} alt="" className="w-9 h-9 rounded-sm object-cover border" />
                            : <div className="w-9 h-9 rounded-sm bg-muted flex items-center justify-center"><Package className="w-4 h-4 text-muted-foreground" /></div>}
                        <div className="flex-1 min-w-0">
                            <p className="text-sm font-medium truncate">{describeItem(it)}</p>
                            {it.requires_refrigeration && <Badge variant="outline" className="text-[10px] mt-0.5"><Snowflake className="w-3 h-3 mr-1" />Cold</Badge>}
                        </div>
                        <Button type="button" variant="ghost" size="icon" className="h-8 w-8" onClick={() => edit(i)} title="Edit"><Pencil className="w-4 h-4" /></Button>
                        <Button type="button" variant="ghost" size="icon" className="h-8 w-8" onClick={() => remove(i)} title="Remove"><Trash2 className="w-4 h-4 text-muted-foreground" /></Button>
                    </div>
                ))}
            </div>
        </div>
    );
}

export default ItemsBuilder;
