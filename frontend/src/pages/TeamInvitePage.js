// /team/invite/:token — public invite landing page.
// Logged out: preview + Log in / Sign up (?next= back here). Logged in: Accept.
import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import { Building2, Loader2, ShieldCheck, XCircle } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { useAuth } from '@/contexts/AuthContext';
import { usePermissions } from '@/hooks/usePermissions';
import { apiError } from '@/lib/apiError';
import { loginTo } from '@/lib/nextPath';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function TeamInvitePage() {
    const { token } = useParams();
    const navigate = useNavigate();
    const { user, loading: authLoading, logout } = useAuth();
    const { setActingAs, refresh } = usePermissions();
    const [invite, setInvite] = useState(null);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(true);
    const [accepting, setAccepting] = useState(false);
    const [permLabels, setPermLabels] = useState({});

    const here = `/team/invite/${token}`;

    useEffect(() => {
        let alive = true;
        (async () => {
            try {
                const res = await axios.get(`${API}/team/invites/${token}`, { skipActAs: true });
                if (alive) setInvite(res.data);
            } catch (err) {
                if (alive) setError(apiError(err, 'This invite link is invalid or has been cancelled'));
            } finally {
                if (alive) setLoading(false);
            }
        })();
        return () => { alive = false; };
    }, [token]);

    // Friendly permission names (catalogue needs auth; skip when logged out)
    useEffect(() => {
        if (!user) return;
        axios.get(`${API}/team/permissions`, { skipActAs: true })
            .then((res) => {
                const map = {};
                (res.data.permissions || []).forEach((p) => { map[p.key] = p.label; });
                setPermLabels(map);
            })
            .catch(() => {});
    }, [user]);

    const accept = async () => {
        setAccepting(true);
        try {
            const res = await axios.post(`${API}/team/invites/${token}/accept`, null, { skipActAs: true });
            await refresh();
            setActingAs(res.data.owner_id);
            toast.success(`You're now on the ${res.data.business_name} team`);
            navigate('/dashboard');
        } catch (err) {
            toast.error(apiError(err, 'Could not accept the invite'));
        } finally {
            setAccepting(false);
        }
    };

    const switchAccount = () => {
        logout();
        navigate(loginTo(here));
    };

    return (
        <div className="min-h-screen flex items-center justify-center bg-muted/30 p-4">
            <Card className="w-full max-w-md rounded-sm" data-testid="team-invite-card">
                {loading || authLoading ? (
                    <CardContent className="py-16 flex justify-center"><Loader2 className="w-6 h-6 animate-spin" /></CardContent>
                ) : error || !invite ? (
                    <CardContent className="py-12 text-center space-y-3">
                        <XCircle className="w-10 h-10 mx-auto text-destructive" />
                        <p className="font-medium">{error || 'Invite not found'}</p>
                        <p className="text-sm text-muted-foreground">Ask the business owner to send you a new invite.</p>
                        <Button asChild variant="outline" className="rounded-sm"><Link to="/">Go to strapQ</Link></Button>
                    </CardContent>
                ) : (
                    <>
                        <CardHeader className="text-center">
                            {invite.business_logo_url ? (
                                <img src={invite.business_logo_url} alt="" className="w-14 h-14 rounded-sm object-cover mx-auto mb-2" />
                            ) : (
                                <Building2 className="w-12 h-12 mx-auto text-primary mb-2" />
                            )}
                            <CardTitle className="font-heading text-xl">Join {invite.business_name}</CardTitle>
                            <CardDescription>
                                {invite.owner_name} invited you to their strapQ team
                                {invite.label ? ` (${invite.label})` : ''}.
                            </CardDescription>
                        </CardHeader>
                        <CardContent className="space-y-5">
                            <div className="rounded-sm border p-3 space-y-2">
                                <div className="flex items-center gap-2">
                                    <ShieldCheck className="w-4 h-4 text-primary" />
                                    <span className="text-sm">Role:</span>
                                    <span className="font-medium">{invite.role?.name}</span>
                                </div>
                                {invite.role?.description && (
                                    <p className="text-xs text-muted-foreground">{invite.role.description}</p>
                                )}
                                <div className="flex flex-wrap gap-1.5">
                                    {(invite.role?.permissions || []).map((p) => (
                                        <Badge key={p} variant="outline" className="rounded-sm font-normal text-xs">
                                            {permLabels[p] || p}
                                        </Badge>
                                    ))}
                                </div>
                            </div>

                            {invite.status !== 'pending' ? (
                                <div className="text-center space-y-3">
                                    <p className="text-sm text-muted-foreground">
                                        {invite.status === 'active' ? 'This invite has already been accepted.' : 'This invite is no longer valid.'}
                                    </p>
                                    <Button asChild className="rounded-sm"><Link to={user ? '/dashboard' : loginTo('/dashboard')}>Continue</Link></Button>
                                </div>
                            ) : user ? (
                                <div className="space-y-3">
                                    <Button className="w-full rounded-sm" onClick={accept} disabled={accepting} data-testid="accept-invite-btn">
                                        {accepting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                                        Accept invite
                                    </Button>
                                    <p className="text-xs text-center text-muted-foreground">
                                        Signed in as {user.email}
                                        {invite.email_hint ? ` · invite sent to ${invite.email_hint}` : ''}.{' '}
                                        <button type="button" className="underline" onClick={switchAccount}>Use another account</button>
                                    </p>
                                </div>
                            ) : (
                                <div className="space-y-3">
                                    {invite.email_hint && (
                                        <p className="text-xs text-center text-muted-foreground">
                                            Use the account for {invite.email_hint}.
                                        </p>
                                    )}
                                    <Button asChild className="w-full rounded-sm" data-testid="invite-login-btn">
                                        <Link to={loginTo(here)}>Log in to accept</Link>
                                    </Button>
                                    <Button asChild variant="outline" className="w-full rounded-sm" data-testid="invite-signup-btn">
                                        <Link to={`/register?next=${encodeURIComponent(here)}`}>Create a strapQ account</Link>
                                    </Button>
                                </div>
                            )}
                        </CardContent>
                    </>
                )}
            </Card>
        </div>
    );
}

