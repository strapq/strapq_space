import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { apiError } from '@/lib/apiError';
import { toast } from 'sonner';
import { Globe, Copy, ExternalLink, Loader2, ShieldCheck, Lock, Share2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const NETWORKS = [
    ['instagram', 'Instagram', '@yourshop'], ['facebook', 'Facebook', 'facebook.com/yourshop'],
    ['x', 'X (Twitter)', '@yourshop'], ['linkedin', 'LinkedIn', 'linkedin.com/company/…'],
    ['tiktok', 'TikTok', '@yourshop'], ['whatsapp', 'WhatsApp', '0803 123 4567'],
];

/** Owner view of the public business page: shareable link, social links (editable once verified). */
export function BusinessPageSettings() {
    const [page, setPage] = useState(null);
    const [links, setLinks] = useState({});
    const [saving, setSaving] = useState(false);

    useEffect(() => {
        axios.get(`${API}/business/me`).then((res) => {
            setPage(res.data);
            // Show what was saved; users can type handles — the API turns them into links
            setLinks(Object.fromEntries(NETWORKS.map(([k]) => [k, res.data.social_links?.[k] || ''])));
        }).catch(() => setPage(false));
    }, []);

    if (page === false) return null;            // not a business account
    if (!page) return null;

    const copy = async () => {
        try { await navigator.clipboard.writeText(page.share_url); toast.success('Link copied'); }
        catch { toast.error('Could not copy — select the link and copy it'); }
    };
    const share = () => {
        if (navigator.share) navigator.share({ title: page.business_name, url: page.share_url }).catch(() => {});
        else copy();
    };
    const save = async () => {
        setSaving(true);
        try {
            const res = await axios.put(`${API}/business/me`, { social_links: links });
            setPage(res.data);
            setLinks(Object.fromEntries(NETWORKS.map(([k]) => [k, res.data.social_links?.[k] || ''])));
            toast.success('Business page updated');
        } catch (err) {
            toast.error(apiError(err, 'Could not save your links'));
        } finally {
            setSaving(false);
        }
    };

    return (
        <Card className="rounded-sm" data-testid="business-page-settings">
            <CardHeader className="pb-3">
                <CardTitle className="text-lg flex items-center gap-2 flex-wrap">
                    <Globe className="w-5 h-5 text-primary" /> Public business page
                    {page.verified
                        ? <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100"><ShieldCheck className="w-3 h-3 mr-1" />Verified · in directory</Badge>
                        : <Badge variant="outline" className="text-amber-700 border-amber-300">Not verified</Badge>}
                </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
                {page.share_url ? (
                    <div className="flex gap-2">
                        <Input readOnly value={page.share_url} className="rounded-sm bg-muted/40 font-mono text-xs" onFocus={(e) => e.target.select()} />
                        <Button type="button" variant="outline" size="icon" onClick={copy} title="Copy link"><Copy className="w-4 h-4" /></Button>
                        <Button type="button" variant="outline" size="icon" onClick={share} title="Share"><Share2 className="w-4 h-4" /></Button>
                        <Link to={`/biz/${page.business_slug}`} target="_blank"><Button type="button" variant="outline" size="icon" title="Open"><ExternalLink className="w-4 h-4" /></Button></Link>
                    </div>
                ) : (
                    <p className="text-sm text-muted-foreground">Add your business name above to get a page link.</p>
                )}

                {!page.can_edit ? (
                    <div className="rounded-sm border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 flex items-start gap-2">
                        <Lock className="w-4 h-4 mt-0.5 shrink-0" />
                        <span>Once your business is verified you can add social links and your page appears when others search for partners. <Link to="/verification" className="underline font-medium">Verify now</Link></span>
                    </div>
                ) : (
                    <>
                        <p className="text-xs text-muted-foreground">Description, website and logo come from your business details above. Add your social pages:</p>
                        <div className="grid sm:grid-cols-2 gap-3">
                            {NETWORKS.map(([key, label, ph]) => (
                                <div key={key} className="space-y-1">
                                    <Label className="text-xs">{label}</Label>
                                    <Input value={links[key] || ''} placeholder={ph} onChange={(e) => setLinks((l) => ({ ...l, [key]: e.target.value }))}
                                        className="rounded-sm" data-testid={`social-${key}`} />
                                </div>
                            ))}
                        </div>
                        <Button type="button" onClick={save} disabled={saving} className="rounded-sm" data-testid="save-social-links">
                            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Save page links'}
                        </Button>
                    </>
                )}
            </CardContent>
        </Card>
    );
}

export default BusinessPageSettings;
