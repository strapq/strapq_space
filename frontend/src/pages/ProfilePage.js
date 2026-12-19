import { useState, useEffect, useCallback } from 'react';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { cn } from '@/lib/utils';
import axios from 'axios';
import {
    User, Mail, Phone, Building2, Shield, Wallet,
    Bell, MessageCircle, Save, Lock, Eye, EyeOff,
    CheckCircle2, AlertCircle, Loader2, Edit3,
    Smartphone, Star, TrendingUp, Share2, Globe, Copy, MapPin, Truck, Warehouse
} from 'lucide-react';
import { businessTypeGroups, businessTypeLabel } from '@/lib/businessTypes';
import { useFeatures } from '@/hooks/usePublicConfig';
import { BusinessPageSettings } from '@/components/BusinessPageSettings';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// #toggle: WhatsApp options are hidden while features.whatsapp is off (backend WHATSAPP_ENABLED)
const NOTIFICATION_OPTIONS = [
    { id: 'push', label: 'Push Only', icon: Bell, description: 'Browser push notifications' },
    { id: 'push_and_whatsapp', label: 'Push + WhatsApp', icon: MessageCircle, description: 'Push notifications + WhatsApp messages' },
    { id: 'push_and_email', label: 'Push + Email', icon: Mail, description: 'Push notifications + email (registered providers only)' },
    { id: 'whatsapp', label: 'WhatsApp Only', icon: Smartphone, description: 'WhatsApp messages only' },
    { id: 'email', label: 'Email Only', icon: Mail, description: 'Email notifications only (registered providers)' },
];

const TIER_COLOURS = {
    newbie: '#94a3b8', copper: '#b87333', bronze: '#cd7f32',
    silver: '#94a3b8', gold: '#f59e0b', platinum: '#7dd3fc', diamond: '#a78bfa'
};

export default function ProfilePage() {
    const { user, refreshUser } = useAuth();
    const [loading, setLoading] = useState(false);
    const [saving, setSaving] = useState(false);
    const [changingPassword, setChangingPassword] = useState(false);
    const [showPasswordForm, setShowPasswordForm] = useState(false);
    const [showPasswordCurrent, setShowPasswordCurrent] = useState(false);
    const [showPasswordNew, setShowPasswordNew] = useState(false);
    const [editing, setEditing] = useState(false);

    // Profile form
    const [form, setForm] = useState({
        full_name: '',
        email: '',      // only sent when the account has no email yet (phone-only sign-up)
        phone: '',
        whatsapp_number: '',
        business_name: '',
        business_address: '',
        business_city: '',
        business_state: '',
        business_type: '',
        business_description: '',
        business_website: '',
        offers_transportation: false,
        offers_warehousing: false,
        notification_preference: 'push_and_whatsapp',
    });

    // Password form
    const [passwordForm, setPasswordForm] = useState({
        current_password: '',
        new_password: '',
        confirm_password: '',
    });

    // Channel info
    const [channelInfo, setChannelInfo] = useState(null);
    const { whatsapp: whatsappEnabled } = useFeatures();   // #toggle
    const notificationOptions = NOTIFICATION_OPTIONS.filter(o => whatsappEnabled || !o.id.includes('whatsapp'));

    // Same role/service-aware options as registration
    const profileTypeGroups = businessTypeGroups(user?.active_role, {
        transport: form.offers_transportation,
        storage: form.offers_warehousing,
    });

    const loadProfile = useCallback(() => {
        if (user) {
            setForm({
                full_name: user.full_name || '',
                email: '',
                phone: user.phone || '',
                whatsapp_number: user.whatsapp_number || '',
                business_name: user.business_name || '',
                business_address: user.business_address || '',
                business_city: user.business_city || '',
                business_state: user.business_state || '',
                business_type: user.business_type || '',
                business_description: user.business_description || '',
                business_website: user.business_website || '',
                offers_transportation: !!user.offers_transportation,
                offers_warehousing: !!user.offers_warehousing,
                notification_preference: user.notification_preference || 'push_and_whatsapp',
            });
        }
    }, [user]);

    const fetchChannelInfo = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/user/notification-channel`);
            setChannelInfo(res.data);
        } catch {
            // silently fail
        }
    }, []);

    useEffect(() => {
        loadProfile();
        fetchChannelInfo();
    }, [loadProfile, fetchChannelInfo]);

    const handleSave = async () => {
        if (user?.active_role === 'provider' && !form.offers_transportation && !form.offers_warehousing) {
            toast.error('Tick what you offer — Transportation, Storage or both');
            return;
        }
        setSaving(true);
        try {
            const { email, ...rest } = form;
            const res = await axios.put(`${API}/user/profile`, (!user?.email && email.trim()) ? { ...rest, email: email.trim() } : rest);
            toast.success('Profile updated successfully');
            // Services drive the sidebar (e.g. Carrier Listing) — refresh the session user
            refreshUser?.().catch(() => {});
            // Update form with server response
            setForm(f => ({
                ...f,
                full_name: res.data.full_name || f.full_name,
                phone: res.data.phone || f.phone,
                whatsapp_number: res.data.whatsapp_number || f.whatsapp_number,
                business_name: res.data.business_name || f.business_name,
                notification_preference: res.data.notification_preference || f.notification_preference,
            }));
            setEditing(false);
            fetchChannelInfo();
        } catch (err) {
            toast.error(err.response?.data?.detail || 'Failed to update profile');
        } finally {
            setSaving(false);
        }
    };

    const handlePasswordChange = async (e) => {
        e.preventDefault();
        if (passwordForm.new_password !== passwordForm.confirm_password) {
            toast.error('New passwords do not match');
            return;
        }
        if (passwordForm.new_password.length < 6) {
            toast.error('New password must be at least 6 characters');
            return;
        }
        setChangingPassword(true);
        try {
            await axios.put(`${API}/user/password`, {
                current_password: passwordForm.current_password,
                new_password: passwordForm.new_password,
            });
            toast.success('Password changed successfully');
            setPasswordForm({ current_password: '', new_password: '', confirm_password: '' });
            setShowPasswordForm(false);
        } catch (err) {
            toast.error(err.response?.data?.detail || 'Failed to change password');
        } finally {
            setChangingPassword(false);
        }
    };

    const tierColour = TIER_COLOURS[user?.trust_tier] || TIER_COLOURS.newbie;

    return (
        <DashboardLayout>
            <div className="max-w-3xl mx-auto space-y-6">
                {/* Header */}
                <div className="flex items-center justify-between">
                    <div>
                        <h1 className="font-heading font-bold text-2xl md:text-3xl flex items-center gap-3">
                            <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center">
                                <User className="w-5 h-5 text-white" />
                            </div>
                            Profile & Settings
                        </h1>
                        <p className="text-muted-foreground mt-1">Manage your account, notifications, and preferences</p>
                    </div>
                    {!editing ? (
                        <Button variant="outline" onClick={() => setEditing(true)}>
                            <Edit3 className="w-4 h-4 mr-2" />
                            Edit
                        </Button>
                    ) : (
                        <div className="flex gap-2">
                            <Button variant="outline" onClick={() => { setEditing(false); loadProfile(); }}>Cancel</Button>
                            <Button onClick={handleSave} disabled={saving} className="bg-gradient-to-r from-blue-600 to-indigo-600">
                                {saving ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Save className="w-4 h-4 mr-2" />}
                                Save
                            </Button>
                        </div>
                    )}
                </div>

                {/* Account Summary Card */}
                <div className="bg-card border rounded-xl overflow-hidden">
                    <div className="bg-gradient-to-r from-blue-600 via-indigo-600 to-violet-600 p-6 text-white">
                        <div className="flex items-center gap-4">
                            <div className="w-16 h-16 rounded-full bg-white/20 backdrop-blur flex items-center justify-center text-2xl font-bold">
                                {(user?.full_name || 'U')[0].toUpperCase()}
                            </div>
                            <div>
                                <h2 className="font-bold text-xl">{user?.full_name}</h2>
                                <p className="text-white/80 text-sm">{user?.email}</p>
                                <div className="flex items-center gap-2 mt-1">
                                    <Badge className="bg-white/20 text-white border-0 text-xs capitalize">
                                        {user?.active_role}
                                    </Badge>
                                    <Badge
                                        className="border-0 text-xs capitalize"
                                        style={{ backgroundColor: tierColour + '33', color: tierColour === '#94a3b8' ? '#fff' : tierColour }}
                                    >
                                        <Star className="w-3 h-3 mr-1" />
                                        {user?.trust_tier}
                                    </Badge>
                                    {user?.verification_status === 'verified' && (
                                        <Badge className="bg-emerald-500/20 text-emerald-200 border-0 text-xs">
                                            <CheckCircle2 className="w-3 h-3 mr-1" />
                                            Verified
                                        </Badge>
                                    )}
                                </div>
                            </div>
                        </div>
                    </div>

                    {/* Quick Stats */}
                    <div className="grid grid-cols-3 divide-x border-b">
                        <div className="p-4 text-center">
                            <div className="text-xs text-muted-foreground">Wallet</div>
                            <div className="font-bold text-lg mt-0.5">₦{(user?.wallet_balance || 0).toLocaleString()}</div>
                        </div>
                        <div className="p-4 text-center">
                            <div className="text-xs text-muted-foreground">Rating</div>
                            <div className="font-bold text-lg mt-0.5 flex items-center justify-center gap-1">
                                <Star className="w-4 h-4 text-amber-500" />
                                {(user?.rating || 0).toFixed(1)}
                            </div>
                        </div>
                        <div className="p-4 text-center">
                            <div className="text-xs text-muted-foreground">Trust Tier</div>
                            <div className="font-bold text-lg mt-0.5 capitalize" style={{ color: tierColour }}>
                                {user?.trust_tier}
                            </div>
                        </div>
                    </div>
                </div>

                {/* Personal Information */}
                <div className="bg-card border rounded-xl p-6 space-y-5">
                    <h3 className="font-semibold text-lg flex items-center gap-2">
                        <User className="w-5 h-5 text-blue-600" />
                        Personal Information
                    </h3>
                    <div className="grid gap-4">
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label htmlFor="full_name">Full Name</Label>
                                <Input
                                    id="full_name"
                                    value={form.full_name}
                                    onChange={e => setForm(f => ({ ...f, full_name: e.target.value }))}
                                    disabled={!editing}
                                />
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="email">Email</Label>
                                    {user?.email ? (
                                        <>
                                            <Input id="email" value={user.email} disabled className="bg-muted/50" />
                                            <p className="text-xs text-muted-foreground">Email cannot be changed</p>
                                        </>
                                    ) : (
                                        <>
                                            <Input id="email" type="email" placeholder="Add an email (optional)" value={form.email}
                                                onChange={e => setForm(f => ({ ...f, email: e.target.value }))} disabled={!editing} />
                                            <p className="text-xs text-muted-foreground">You signed up with your phone number. Adding an email lets you log in with it and reset your password.</p>
                                        </>
                                    )}
                            </div>
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label htmlFor="phone" className="flex items-center gap-1">
                                    <Phone className="w-3.5 h-3.5" />
                                    Phone Number
                                </Label>
                                <Input
                                    id="phone"
                                    value={form.phone}
                                    onChange={e => setForm(f => ({ ...f, phone: e.target.value }))}
                                    disabled={!editing}
                                    placeholder="+234..."
                                />
                            </div>
                            {/* #toggle: WhatsApp number only matters once WhatsApp notifications work */}
                            {whatsappEnabled && (
                            <div className="space-y-2">
                                <Label htmlFor="whatsapp" className="flex items-center gap-1">
                                    <MessageCircle className="w-3.5 h-3.5 text-emerald-600" />
                                    WhatsApp Number
                                </Label>
                                <Input
                                    id="whatsapp"
                                    value={form.whatsapp_number}
                                    onChange={e => setForm(f => ({ ...f, whatsapp_number: e.target.value }))}
                                    disabled={!editing}
                                    placeholder="Same as phone if blank"
                                />
                                <p className="text-xs text-muted-foreground">
                                    Leave blank to use your phone number for WhatsApp notifications
                                </p>
                            </div>
                            )}
                        </div>
                        <div className="space-y-2">
                            <Label htmlFor="business_name" className="flex items-center gap-1">
                                <Building2 className="w-3.5 h-3.5" />
                                Business Name
                                <span className="text-muted-foreground text-xs">(optional)</span>
                            </Label>
                            <Input
                                id="business_name"
                                value={form.business_name}
                                onChange={e => setForm(f => ({ ...f, business_name: e.target.value }))}
                                disabled={!editing}
                                placeholder="Your company or business name"
                            />
                        </div>
                    </div>
                </div>

                {/* Business Information — visible for merchant/provider */}
                {(user?.active_role === 'merchant' || user?.active_role === 'provider') && (
                    <div className="bg-card border rounded-xl p-6 space-y-5">
                        <h3 className="font-semibold text-lg flex items-center gap-2">
                            <Building2 className="w-5 h-5 text-emerald-600" />
                            Business Information
                        </h3>
                        <div className="grid gap-4">
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                <div className="space-y-2">
                                    <Label>Business Address</Label>
                                    <Input
                                        value={form.business_address}
                                        onChange={e => setForm(f => ({ ...f, business_address: e.target.value }))}
                                        disabled={!editing}
                                        placeholder="Street address"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label>City</Label>
                                    <Input
                                        value={form.business_city}
                                        onChange={e => setForm(f => ({ ...f, business_city: e.target.value }))}
                                        disabled={!editing}
                                        placeholder="e.g. Lagos"
                                    />
                                </div>
                            </div>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                <div className="space-y-2">
                                    <Label>State</Label>
                                    <Input
                                        value={form.business_state}
                                        onChange={e => setForm(f => ({ ...f, business_state: e.target.value }))}
                                        disabled={!editing}
                                        placeholder="e.g. Lagos"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label>{user?.active_role === 'provider' ? 'Specialty' : 'Industry'}</Label>
                                    <select
                                        value={form.business_type}
                                        onChange={e => setForm(f => ({ ...f, business_type: e.target.value }))}
                                        disabled={!editing}
                                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-50"
                                        data-testid="profile-business-type"
                                    >
                                        <option value="">Select...</option>
                                        {/* Keep a legacy/free-text value visible */}
                                        {form.business_type && !profileTypeGroups.some(g => g.options.some(o => o.value === form.business_type)) && (
                                            <option value={form.business_type}>{businessTypeLabel(form.business_type)}</option>
                                        )}
                                        {profileTypeGroups.map(({ group, options }) => {
                                            const items = options.map(o => <option key={o.value} value={o.value}>{o.label}</option>);
                                            return group ? <optgroup key={group} label={group}>{items}</optgroup> : items;
                                        })}
                                    </select>
                                </div>
                            </div>
                            {user?.active_role === 'provider' && (
                                <div className="space-y-2">
                                    <Label>What you offer</Label>
                                    <div className="flex flex-wrap gap-2">
                                        {[
                                            { key: 'offers_transportation', label: 'Transportation', icon: Truck, on: 'border-emerald-500 bg-emerald-50 text-emerald-700 dark:bg-emerald-950/30' },
                                            { key: 'offers_warehousing', label: 'Storage', icon: Warehouse, on: 'border-blue-500 bg-blue-50 text-blue-700 dark:bg-blue-950/30' },
                                        ].map(({ key, label, icon: Icon, on }) => (
                                            <button
                                                key={key}
                                                type="button"
                                                disabled={!editing}
                                                aria-pressed={form[key]}
                                                onClick={() => setForm(f => ({ ...f, [key]: !f[key] }))}
                                                className={cn(
                                                    'flex items-center gap-2 rounded-full border-2 px-4 py-1.5 text-sm font-medium transition-all disabled:cursor-not-allowed',
                                                    form[key] ? on : 'border-border text-muted-foreground',
                                                    editing && 'hover:scale-105'
                                                )}
                                                data-testid={`profile-${key}`}
                                            >
                                                <Icon className="w-4 h-4" />
                                                {label}
                                                {form[key] && <CheckCircle2 className="w-3.5 h-3.5" />}
                                            </button>
                                        ))}
                                    </div>
                                </div>
                            )}
                            <div className="space-y-2">
                                <Label>Business Description</Label>
                                <textarea
                                    value={form.business_description}
                                    onChange={e => setForm(f => ({ ...f, business_description: e.target.value }))}
                                    disabled={!editing}
                                    placeholder="Tell customers about your business..."
                                    rows={3}
                                    className="flex w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                                />
                            </div>
                            <div className="space-y-2">
                                <Label className="flex items-center gap-1">
                                    <Globe className="w-3.5 h-3.5" />
                                    Website
                                </Label>
                                <Input
                                    value={form.business_website}
                                    onChange={e => setForm(f => ({ ...f, business_website: e.target.value }))}
                                    disabled={!editing}
                                    placeholder="https://your-website.com"
                                />
                            </div>
                        </div>

                        {/* Share Business Page */}
                        {user?.business_slug && (
                            <div className="mt-4 p-4 bg-primary/5 rounded-lg border border-primary/20">
                                <h4 className="font-semibold text-sm flex items-center gap-2 mb-2">
                                    <Share2 className="w-4 h-4 text-primary" />
                                    Your Public Business Page
                                </h4>
                                <div className="flex items-center gap-2">
                                    <code className="flex-1 bg-muted px-3 py-2 rounded text-sm font-mono truncate">
                                        {window.location.origin}/biz/{user.business_slug}
                                    </code>
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        onClick={() => {
                                            navigator.clipboard.writeText(`${window.location.origin}/biz/${user.business_slug}`);
                                            toast.success('Link copied!');
                                        }}
                                    >
                                        <Copy className="w-3 h-3 mr-1" />
                                        Copy
                                    </Button>
                                </div>
                                <p className="text-xs text-muted-foreground mt-2">
                                    Share this link on social media so customers and partners can find you
                                </p>
                            </div>
                        )}
                    </div>
                )}

                {/* Notification Preferences */}
                <div className="bg-card border rounded-xl p-6 space-y-5">
                    <div className="flex items-center justify-between">
                        <h3 className="font-semibold text-lg flex items-center gap-2">
                            <Bell className="w-5 h-5 text-blue-600" />
                            Notification Preferences
                        </h3>
                        {channelInfo && (
                            <Badge variant="outline" className="text-xs">
                                {channelInfo.is_registered_provider ? 'Email available' : whatsappEnabled ? 'WhatsApp primary' : 'Push & in-app'}
                            </Badge>
                        )}
                    </div>

                    {whatsappEnabled && channelInfo && !channelInfo.is_registered_provider && (
                        <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3 flex items-start gap-2">
                            <MessageCircle className="w-4 h-4 text-emerald-600 mt-0.5 flex-shrink-0" />
                            <p className="text-sm text-emerald-800">
                                Notifications are sent via WhatsApp deep-links.
                                {channelInfo.is_registered_provider === false && ' Email notifications are available for registered providers with vehicle fleets.'}
                            </p>
                        </div>
                    )}

                    {channelInfo && channelInfo.is_registered_provider && (
                        <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 flex items-start gap-2">
                            <Mail className="w-4 h-4 text-blue-600 mt-0.5 flex-shrink-0" />
                            <p className="text-sm text-blue-800">
                                As a registered provider, you can receive email notifications via ZeptoMail in addition to push{whatsappEnabled ? ' and WhatsApp' : ''}.
                            </p>
                        </div>
                    )}

                    <div className="grid gap-2">
                        {notificationOptions.map(opt => {
                            const Icon = opt.icon;
                            const selected = form.notification_preference === opt.id;
                            const isEmailOption = opt.id.includes('email');
                            const disabled = !editing || (isEmailOption && channelInfo && !channelInfo.is_registered_provider);

                            return (
                                <button
                                    key={opt.id}
                                    type="button"
                                    disabled={disabled}
                                    onClick={() => !disabled && setForm(f => ({ ...f, notification_preference: opt.id }))}
                                    className={cn(
                                        "flex items-center gap-3 p-3 rounded-lg border transition-all text-left",
                                        selected
                                            ? "border-blue-500 bg-blue-50 ring-1 ring-blue-500"
                                            : "border-border",
                                        disabled
                                            ? "opacity-50 cursor-not-allowed"
                                            : "hover:border-blue-300 hover:bg-blue-50/50 cursor-pointer"
                                    )}
                                >
                                    <Icon className={cn("w-5 h-5 flex-shrink-0", selected ? "text-blue-600" : "text-muted-foreground")} />
                                    <div className="flex-1">
                                        <div className={cn("font-medium text-sm", selected && "text-blue-700")}>{opt.label}</div>
                                        <div className="text-xs text-muted-foreground">{opt.description}</div>
                                    </div>
                                    {selected && <CheckCircle2 className="w-5 h-5 text-blue-600 flex-shrink-0" />}
                                    {disabled && isEmailOption && (
                                        <Badge variant="outline" className="text-xs flex-shrink-0">Providers only</Badge>
                                    )}
                                </button>
                            );
                        })}
                    </div>
                </div>

                {/* Public business page: share link + social links (verified businesses) */}
                {(user?.active_role === 'merchant' || user?.active_role === 'provider') && <BusinessPageSettings />}

                {/* Security */}
                <div className="bg-card border rounded-xl p-6 space-y-5">
                    <h3 className="font-semibold text-lg flex items-center gap-2">
                        <Lock className="w-5 h-5 text-blue-600" />
                        Security
                    </h3>

                    {!showPasswordForm ? (
                        <Button variant="outline" onClick={() => setShowPasswordForm(true)}>
                            <Lock className="w-4 h-4 mr-2" />
                            Change Password
                        </Button>
                    ) : (
                        <form onSubmit={handlePasswordChange} className="space-y-4 bg-muted/50 rounded-lg p-4">
                            <div className="space-y-2">
                                <Label>Current Password</Label>
                                <div className="relative">
                                    <Input
                                        type={showPasswordCurrent ? "text" : "password"}
                                        value={passwordForm.current_password}
                                        onChange={e => setPasswordForm(f => ({ ...f, current_password: e.target.value }))}
                                        required
                                    />
                                    <button
                                        type="button"
                                        className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"
                                        onClick={() => setShowPasswordCurrent(!showPasswordCurrent)}
                                    >
                                        {showPasswordCurrent ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                                    </button>
                                </div>
                            </div>
                            <div className="space-y-2">
                                <Label>New Password</Label>
                                <div className="relative">
                                    <Input
                                        type={showPasswordNew ? "text" : "password"}
                                        value={passwordForm.new_password}
                                        onChange={e => setPasswordForm(f => ({ ...f, new_password: e.target.value }))}
                                        required
                                        minLength={6}
                                    />
                                    <button
                                        type="button"
                                        className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"
                                        onClick={() => setShowPasswordNew(!showPasswordNew)}
                                    >
                                        {showPasswordNew ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                                    </button>
                                </div>
                            </div>
                            <div className="space-y-2">
                                <Label>Confirm New Password</Label>
                                <Input
                                    type="password"
                                    value={passwordForm.confirm_password}
                                    onChange={e => setPasswordForm(f => ({ ...f, confirm_password: e.target.value }))}
                                    required
                                />
                            </div>
                            <div className="flex gap-2">
                                <Button type="button" variant="outline" onClick={() => {
                                    setShowPasswordForm(false);
                                    setPasswordForm({ current_password: '', new_password: '', confirm_password: '' });
                                }}>
                                    Cancel
                                </Button>
                                <Button type="submit" disabled={changingPassword}>
                                    {changingPassword ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Lock className="w-4 h-4 mr-2" />}
                                    Change Password
                                </Button>
                            </div>
                        </form>
                    )}
                </div>

                {/* Verification Status */}
                <div className="bg-card border rounded-xl p-6 space-y-4">
                    <h3 className="font-semibold text-lg flex items-center gap-2">
                        <Shield className="w-5 h-5 text-blue-600" />
                        Verification Status
                    </h3>
                    <div className="flex items-center gap-3 p-4 rounded-lg bg-muted/50">
                        {user?.verification_status === 'verified' ? (
                            <CheckCircle2 className="w-8 h-8 text-emerald-600" />
                        ) : user?.verification_status === 'under_review' ? (
                            <Loader2 className="w-8 h-8 text-amber-500 animate-spin" />
                        ) : (
                            <AlertCircle className="w-8 h-8 text-muted-foreground" />
                        )}
                        <div>
                            <div className="font-medium capitalize">
                                {user?.verification_status === 'verified' ? 'Fully Verified' :
                                 user?.verification_status === 'under_review' ? 'Under Review' :
                                 user?.verification_status === 'rejected' ? 'Needs Attention' :
                                 'Not Yet Submitted'}
                            </div>
                            <p className="text-sm text-muted-foreground">
                                {user?.verification_status === 'verified'
                                    ? 'Your identity has been verified. You have full platform access.'
                                    : user?.verification_status === 'under_review'
                                    ? 'Your documents are being reviewed. We\'ll notify you once complete.'
                                    : 'Complete your verification to unlock all features.'}
                            </p>
                        </div>
                    </div>
                    {user?.verification_status !== 'verified' && (
                        <Button variant="outline" onClick={() => window.location.href = '/verification'}>
                            <Shield className="w-4 h-4 mr-2" />
                            Go to Verification
                        </Button>
                    )}
                </div>
            </div>
        </DashboardLayout>
    );
}
