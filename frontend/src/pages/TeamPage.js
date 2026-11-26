import { useCallback, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import {
    Plus, Users, Shield, Copy, Trash2, Loader2, Mail, RefreshCw, Pencil, MessageCircle, UserX, Check,
} from 'lucide-react';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Checkbox } from '@/components/ui/checkbox';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_STYLES = {
    active: 'bg-green-100 text-green-800 border-green-200',
    pending: 'bg-amber-100 text-amber-800 border-amber-200',
    revoked: 'bg-muted text-muted-foreground',
};

const absoluteLink = (member) => {
    if (!member) return '';
    if (member.invite_link && /^https?:\/\//.test(member.invite_link)) return member.invite_link;
    return member.invite_path ? `${window.location.origin}${member.invite_path}` : '';
};

const whatsappShare = (link, businessName, roleName) => {
    const text = `You've been invited to join ${businessName || 'our team'} on strapQ`
        + `${roleName ? ` as ${roleName}` : ''}. Accept here: ${link}`;
    return `https://wa.me/?text=${encodeURIComponent(text)}`;
};

const copy = async (text) => {
    try {
        await navigator.clipboard.writeText(text);
        toast.success('Invite link copied');
    } catch {
        toast.error('Could not copy — select the link and copy it manually');
    }
};

export default function TeamPage() {
    const [tab, setTab] = useState('members');
    const [catalogue, setCatalogue] = useState({ groups: [], presets: [], permissions: [] });
    const [roles, setRoles] = useState([]);
    const [members, setMembers] = useState([]);
    const [owner, setOwner] = useState(null);
    const [loading, setLoading] = useState(true);

    const [inviteOpen, setInviteOpen] = useState(false);
    const [roleDialog, setRoleDialog] = useState({ open: false, role: null });

    const load = useCallback(async () => {
        try {
            const [cat, r, m] = await Promise.all([
                axios.get(`${API}/team/permissions`),
                axios.get(`${API}/team/roles`),
                axios.get(`${API}/team/members`),
            ]);
            setCatalogue(cat.data);
            setRoles(r.data.roles || []);
            setMembers(m.data.members || []);
            setOwner(m.data.owner || null);
        } catch (error) {
            toast.error(apiError(error, 'Failed to load your team'));
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);

    const permLabel = useMemo(() => {
        const map = {};
        (catalogue.permissions || []).forEach((p) => { map[p.key] = p.label; });
        return (key) => map[key] || key;
    }, [catalogue]);

    const changeRole = async (member, roleId) => {
        try {
            await axios.patch(`${API}/team/members/${member.id}`, { role_id: roleId });
            toast.success('Role updated');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Failed to change role'));
        }
    };

    const revoke = async (member) => {
        const who = member.name || member.email;
        const verb = member.status === 'pending' ? 'Cancel the invite for' : 'Remove';
        if (!window.confirm(`${verb} ${who}? They will lose access to this business immediately.`)) return;
        try {
            await axios.delete(`${API}/team/members/${member.id}`);
            toast.success(member.status === 'pending' ? 'Invite cancelled' : 'Member removed');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Failed to remove member'));
        }
    };

    const resend = async (member) => {
        try {
            const res = await axios.post(`${API}/team/members/${member.id}/resend`);
            toast.success(res.data.email_sent || res.data.notified
                ? 'Invite sent again'
                : 'Invite refreshed — share the link with them directly');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Failed to resend invite'));
        }
    };

    const deleteRole = async (role) => {
        if (!window.confirm(`Delete the role "${role.name}"?`)) return;
        try {
            await axios.delete(`${API}/team/roles/${role.id}`);
            toast.success('Role deleted');
            load();
        } catch (error) {
            toast.error(apiError(error, 'Failed to delete role'));
        }
    };

    const businessName = owner?.business_name;
    const visibleMembers = members.filter((m) => m.status !== 'revoked');
    const revokedMembers = members.filter((m) => m.status === 'revoked');

    return (
        <DashboardLayout>
            <div className="space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div>
                        <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="team-title">Team</h1>
                        <p className="text-muted-foreground mt-1">
                            Invite staff, give them a role, and control what they can do for {businessName || 'your business'}.
                        </p>
                    </div>
                    <div className="flex gap-2">
                        {tab === 'roles' ? (
                            <Button className="rounded-sm" onClick={() => setRoleDialog({ open: true, role: null })}
                                data-testid="create-role-btn">
                                <Plus className="w-4 h-4 mr-2" /> New role
                            </Button>
                        ) : (
                            <Button className="rounded-sm" onClick={() => setInviteOpen(true)} disabled={loading}
                                data-testid="invite-member-btn">
                                <Plus className="w-4 h-4 mr-2" /> Invite member
                            </Button>
                        )}
                    </div>
                </div>

                <Tabs value={tab} onValueChange={setTab}>
                    <TabsList>
                        <TabsTrigger value="members" data-testid="tab-members">
                            <Users className="w-4 h-4 mr-2" /> Members
                        </TabsTrigger>
                        <TabsTrigger value="roles" data-testid="tab-roles">
                            <Shield className="w-4 h-4 mr-2" /> Roles
                        </TabsTrigger>
                    </TabsList>

                    <TabsContent value="members" className="mt-4">
                        {loading ? (
                            <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>
                        ) : (
                            <Card className="rounded-sm">
                                <CardContent className="p-0 divide-y">
                                    {owner && (
                                        <div className="flex items-center justify-between gap-4 p-4">
                                            <div className="min-w-0">
                                                <p className="font-medium truncate">{owner.name}</p>
                                                <p className="text-sm text-muted-foreground truncate">{owner.email}</p>
                                            </div>
                                            <Badge variant="outline" className="rounded-sm">Owner · full access</Badge>
                                        </div>
                                    )}
                                    {visibleMembers.length === 0 && (
                                        <div className="text-center py-10 px-4">
                                            <Users className="w-10 h-10 mx-auto text-muted-foreground mb-3" />
                                            <p className="font-medium">No team members yet</p>
                                            <p className="text-sm text-muted-foreground mt-1">
                                                Invite an agent to book deliveries for you — they never see your wallet unless you allow it.
                                            </p>
                                        </div>
                                    )}
                                    {visibleMembers.map((m) => (
                                        <MemberRow key={m.id} member={m} roles={roles} businessName={businessName}
                                            onRole={changeRole} onRevoke={revoke} onResend={resend} />
                                    ))}
                                </CardContent>
                            </Card>
                        )}
                        {revokedMembers.length > 0 && (
                            <p className="text-xs text-muted-foreground mt-3">
                                {revokedMembers.length} removed member(s) hidden. Invite them again to restore access.
                            </p>
                        )}
                    </TabsContent>

                    <TabsContent value="roles" className="mt-4">
                        {loading ? (
                            <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>
                        ) : (
                            <div className="grid gap-4 md:grid-cols-2">
                                {roles.map((role) => (
                                    <Card key={role.id} className="rounded-sm" data-testid={`role-${role.name}`}>
                                        <CardHeader className="pb-2">
                                            <div className="flex items-start justify-between gap-2">
                                                <div>
                                                    <CardTitle className="font-heading text-lg flex items-center gap-2">
                                                        {role.name}
                                                        {role.is_system && <Badge variant="secondary" className="rounded-sm text-xs">Preset</Badge>}
                                                    </CardTitle>
                                                    {role.description && <CardDescription>{role.description}</CardDescription>}
                                                </div>
                                                <div className="flex gap-1">
                                                    <Button variant="ghost" size="icon" title="Edit role"
                                                        onClick={() => setRoleDialog({ open: true, role })}>
                                                        <Pencil className="w-4 h-4" />
                                                    </Button>
                                                    <Button variant="ghost" size="icon" title="Delete role"
                                                        disabled={role.member_count > 0} onClick={() => deleteRole(role)}>
                                                        <Trash2 className="w-4 h-4" />
                                                    </Button>
                                                </div>
                                            </div>
                                        </CardHeader>
                                        <CardContent>
                                            <div className="flex flex-wrap gap-1.5">
                                                {role.permissions.map((p) => (
                                                    <Badge key={p} variant="outline" className="rounded-sm font-normal">{permLabel(p)}</Badge>
                                                ))}
                                            </div>
                                            <p className="text-xs text-muted-foreground mt-3">
                                                {role.member_count} member{role.member_count === 1 ? '' : 's'}
                                            </p>
                                        </CardContent>
                                    </Card>
                                ))}
                            </div>
                        )}
                    </TabsContent>
                </Tabs>
            </div>

            <InviteDialog open={inviteOpen} onOpenChange={setInviteOpen} roles={roles}
                businessName={businessName} onDone={load} />
            <RoleDialog state={roleDialog} onClose={() => setRoleDialog({ open: false, role: null })}
                catalogue={catalogue} onDone={load} />
        </DashboardLayout>
    );
}

function MemberRow({ member, roles, businessName, onRole, onRevoke, onResend }) {
    const link = absoluteLink(member);
    const pending = member.status === 'pending';
    return (
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 p-4" data-testid={`member-${member.id}`}>
            <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-medium truncate">{member.name || member.email}</p>
                    <Badge variant="outline" className={`rounded-sm capitalize ${STATUS_STYLES[member.status] || ''}`}>
                        {pending ? 'Invite pending' : member.status}
                    </Badge>
                    {member.label && <span className="text-xs text-muted-foreground">· {member.label}</span>}
                </div>
                {member.name && <p className="text-sm text-muted-foreground truncate">{member.email}</p>}
            </div>
            <div className="flex items-center gap-2 flex-wrap">
                <Select value={member.role_id} onValueChange={(v) => v !== member.role_id && onRole(member, v)}>
                    <SelectTrigger className="w-40 rounded-sm h-9"><SelectValue placeholder="Role" /></SelectTrigger>
                    <SelectContent>
                        {roles.map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
                    </SelectContent>
                </Select>
                {pending && link && (
                    <>
                        <Button variant="outline" size="sm" className="rounded-sm" onClick={() => copy(link)} title="Copy invite link">
                            <Copy className="w-4 h-4" />
                        </Button>
                        <Button variant="outline" size="sm" className="rounded-sm" asChild title="Share on WhatsApp">
                            <a href={whatsappShare(link, businessName, member.role?.name)} target="_blank" rel="noreferrer">
                                <MessageCircle className="w-4 h-4" />
                            </a>
                        </Button>
                        <Button variant="outline" size="sm" className="rounded-sm" onClick={() => onResend(member)} title="Resend invite">
                            <RefreshCw className="w-4 h-4" />
                        </Button>
                    </>
                )}
                <Button variant="ghost" size="sm" className="rounded-sm text-destructive" onClick={() => onRevoke(member)}
                    title={pending ? 'Cancel invite' : 'Remove member'}>
                    <UserX className="w-4 h-4" />
                </Button>
            </div>
        </div>
    );
}

function InviteDialog({ open, onOpenChange, roles, businessName, onDone }) {
    const [form, setForm] = useState({ email: '', role_id: '', label: '' });
    const [submitting, setSubmitting] = useState(false);
    const [result, setResult] = useState(null);

    useEffect(() => {
        if (open) {
            setResult(null);
            const agent = roles.find((r) => r.name === 'Agent');
            setForm({ email: '', role_id: agent?.id || roles[0]?.id || '', label: '' });
        }
    }, [open, roles]);

    const submit = async (e) => {
        e.preventDefault();
        if (!form.email.trim() || !form.role_id) {
            toast.error('Enter an email and pick a role');
            return;
        }
        setSubmitting(true);
        try {
            const res = await axios.post(`${API}/team/members`, {
                email: form.email.trim(), role_id: form.role_id, label: form.label.trim() || null,
            });
            setResult(res.data);
            onDone();
        } catch (error) {
            toast.error(apiError(error, 'Failed to send invite'));
        } finally {
            setSubmitting(false);
        }
    };

    const link = absoluteLink(result);
    const roleName = result?.role?.name;

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-md">
                <DialogHeader>
                    <DialogTitle className="font-heading">{result ? 'Invite created' : 'Invite a team member'}</DialogTitle>
                    <DialogDescription>
                        {result
                            ? 'Share the link so they can join — it works for new and existing strapQ users.'
                            : 'They will act for your business with the permissions of the role you choose.'}
                    </DialogDescription>
                </DialogHeader>

                {result ? (
                    <div className="space-y-4 mt-2">
                        <div className="text-sm space-y-1">
                            {result.notified && (
                                <p className="flex items-center gap-2"><Check className="w-4 h-4 text-green-600" /> In-app notification sent</p>
                            )}
                            {result.email_sent ? (
                                <p className="flex items-center gap-2"><Mail className="w-4 h-4 text-green-600" /> Email sent to {result.email}</p>
                            ) : (
                                <p className="text-muted-foreground">We couldn't email them — share the link below on WhatsApp or SMS.</p>
                            )}
                        </div>
                        <div className="flex gap-2">
                            <Input readOnly value={link} className="rounded-sm text-xs" onFocus={(e) => e.target.select()}
                                data-testid="invite-link" />
                            <Button type="button" variant="outline" className="rounded-sm" onClick={() => copy(link)}>
                                <Copy className="w-4 h-4" />
                            </Button>
                        </div>
                        <div className="flex gap-2">
                            <Button asChild className="rounded-sm flex-1 bg-green-600 hover:bg-green-700">
                                <a href={whatsappShare(link, businessName, roleName)} target="_blank" rel="noreferrer">
                                    <MessageCircle className="w-4 h-4 mr-2" /> Share on WhatsApp
                                </a>
                            </Button>
                            <Button type="button" variant="outline" className="rounded-sm" onClick={() => onOpenChange(false)}>
                                Done
                            </Button>
                        </div>
                    </div>
                ) : (
                    <form onSubmit={submit} className="space-y-4 mt-2">
                        <div className="space-y-2">
                            <Label>Email *</Label>
                            <Input type="email" placeholder="agent@example.com" value={form.email} className="rounded-sm"
                                onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="invite-email" />
                        </div>
                        <div className="space-y-2">
                            <Label>Role *</Label>
                            <Select value={form.role_id} onValueChange={(v) => setForm({ ...form, role_id: v })}>
                                <SelectTrigger className="rounded-sm" data-testid="invite-role"><SelectValue placeholder="Pick a role" /></SelectTrigger>
                                <SelectContent>
                                    {roles.map((r) => <SelectItem key={r.id} value={r.id}>{r.name}</SelectItem>)}
                                </SelectContent>
                            </Select>
                            {form.role_id && (
                                <p className="text-xs text-muted-foreground">
                                    {roles.find((r) => r.id === form.role_id)?.description}
                                </p>
                            )}
                        </div>
                        <div className="space-y-2">
                            <Label>Label (optional)</Label>
                            <Input placeholder="e.g. Ikeja front desk" value={form.label} className="rounded-sm"
                                onChange={(e) => setForm({ ...form, label: e.target.value })} />
                        </div>
                        <Button type="submit" className="w-full rounded-sm" disabled={submitting} data-testid="send-invite-btn">
                            {submitting ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Mail className="w-4 h-4 mr-2" />}
                            Create invite
                        </Button>
                    </form>
                )}
            </DialogContent>
        </Dialog>
    );
}

function RoleDialog({ state, onClose, catalogue, onDone }) {
    const editing = state.role;
    const [form, setForm] = useState({ name: '', description: '', permissions: [] });
    const [submitting, setSubmitting] = useState(false);

    useEffect(() => {
        if (state.open) {
            setForm(editing
                ? { name: editing.name, description: editing.description || '', permissions: [...editing.permissions] }
                : { name: '', description: '', permissions: [] });
        }
    }, [state.open, editing]);

    const toggle = (key, on) => setForm((f) => ({
        ...f,
        permissions: on ? [...new Set([...f.permissions, key])] : f.permissions.filter((p) => p !== key),
    }));

    const applyPreset = (preset) => setForm((f) => ({
        ...f,
        name: f.name || (editing ? f.name : preset.name),
        description: f.description || preset.description || '',
        permissions: preset.permissions.filter((p) => p !== '*'),
    }));

    const submit = async (e) => {
        e.preventDefault();
        if (!form.name.trim()) return toast.error('Give the role a name');
        if (form.permissions.length === 0) return toast.error('Pick at least one permission');
        setSubmitting(true);
        const body = { name: form.name.trim(), description: form.description.trim() || null, permissions: form.permissions };
        try {
            if (editing) await axios.patch(`${API}/team/roles/${editing.id}`, body);
            else await axios.post(`${API}/team/roles`, body);
            toast.success(editing ? 'Role updated' : 'Role created');
            onClose();
            onDone();
        } catch (error) {
            toast.error(apiError(error, 'Failed to save role'));
        } finally {
            setSubmitting(false);
        }
    };

    const presets = (catalogue.presets || []).filter((p) => p.name !== 'Owner');

    return (
        <Dialog open={state.open} onOpenChange={(o) => !o && onClose()}>
            <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle className="font-heading">{editing ? `Edit ${editing.name}` : 'New role'}</DialogTitle>
                    <DialogDescription>Choose exactly what people with this role can do.</DialogDescription>
                </DialogHeader>
                <form onSubmit={submit} className="space-y-4 mt-2">
                    <div className="grid gap-3 sm:grid-cols-2">
                        <div className="space-y-2">
                            <Label>Name *</Label>
                            <Input value={form.name} placeholder="e.g. Agent" className="rounded-sm" maxLength={80}
                                onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="role-name" />
                        </div>
                        <div className="space-y-2">
                            <Label>Description</Label>
                            <Input value={form.description} className="rounded-sm" maxLength={255}
                                onChange={(e) => setForm({ ...form, description: e.target.value })} />
                        </div>
                    </div>

                    {presets.length > 0 && (
                        <div className="space-y-2">
                            <Label className="text-xs text-muted-foreground">Start from a preset</Label>
                            <div className="flex flex-wrap gap-2">
                                {presets.map((p) => (
                                    <Button key={p.name} type="button" variant="outline" size="sm" className="rounded-sm"
                                        onClick={() => applyPreset(p)}>
                                        {p.name}
                                    </Button>
                                ))}
                            </div>
                        </div>
                    )}

                    <div className="space-y-4">
                        {(catalogue.groups || []).map((group) => (
                            <div key={group.name}>
                                <p className="text-sm font-medium mb-2">{group.name}</p>
                                <div className="grid gap-2 sm:grid-cols-2">
                                    {group.permissions.map((p) => (
                                        <label key={p.key}
                                            className={`flex items-center gap-2 text-sm ${p.available ? 'cursor-pointer' : 'opacity-50'}`}>
                                            <Checkbox checked={form.permissions.includes(p.key)} disabled={!p.available}
                                                onCheckedChange={(v) => toggle(p.key, !!v)} data-testid={`perm-${p.key}`} />
                                            <span>{p.label}</span>
                                            {!p.available && <span className="text-xs text-muted-foreground">(coming soon)</span>}
                                        </label>
                                    ))}
                                </div>
                            </div>
                        ))}
                    </div>

                    <Button type="submit" className="w-full rounded-sm" disabled={submitting} data-testid="save-role-btn">
                        {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                        {editing ? 'Save changes' : 'Create role'}
                    </Button>
                </form>
            </DialogContent>
        </Dialog>
    );
}

