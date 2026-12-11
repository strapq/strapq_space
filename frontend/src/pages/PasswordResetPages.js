import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { PasswordInput } from '@/components/PasswordInput';
import { Label } from '@/components/ui/label';
import { toast } from 'sonner';
import { Package, Loader2, MailCheck, KeyRound } from 'lucide-react';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

function Shell({ title, subtitle, children }) {
    return (
        <div className="min-h-screen flex items-center justify-center p-8 bg-background">
            <div className="w-full max-w-md">
                <Link to="/" className="flex items-center gap-2 mb-10">
                    <div className="w-10 h-10 bg-primary rounded-sm flex items-center justify-center">
                        <Package className="w-6 h-6 text-primary-foreground" />
                    </div>
                    <span className="font-heading font-bold text-2xl tracking-tight">strapQ</span>
                </Link>
                <h1 className="font-heading font-bold text-3xl mb-2">{title}</h1>
                <p className="text-muted-foreground mb-8">{subtitle}</p>
                {children}
            </div>
        </div>
    );
}

export function ForgotPasswordPage() {
    const [email, setEmail] = useState('');
    const [loading, setLoading] = useState(false);
    const [sent, setSent] = useState(null);

    const submit = async (e) => {
        e.preventDefault();
        if (!email) return;
        setLoading(true);
        try {
            const res = await axios.post(`${API}/auth/forgot-password`, { email: email.trim().toLowerCase() });
            setSent(res.data);
        } catch (error) {
            toast.error(apiError(error, 'Could not send the reset link'));
        } finally {
            setLoading(false);
        }
    };

    if (sent) {
        return (
            <Shell title="Check your email" subtitle={sent.message}>
                <div className="flex items-center gap-3 p-4 rounded-sm border bg-muted/40 text-sm">
                    <MailCheck className="w-5 h-5 text-primary shrink-0" />
                    The link expires soon and works once. Check spam if you don't see it.
                </div>
                {sent.dev_reset_link && (
                    <p className="text-xs text-muted-foreground mt-4">
                        Dev mode (no email configured): <Link to={sent.dev_reset_link} className="text-primary underline">open reset link</Link>
                    </p>
                )}
                <p className="text-center text-muted-foreground mt-8">
                    <Link to="/login" className="text-foreground font-medium hover:underline">Back to sign in</Link>
                </p>
            </Shell>
        );
    }

    return (
        <Shell title="Forgot your password?" subtitle="Enter your account email and we'll send you a reset link.">
            <form onSubmit={submit} className="space-y-6">
                <div className="space-y-2">
                    <Label htmlFor="email">Email</Label>
                    <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)}
                        placeholder="you@business.com" className="rounded-sm h-11" data-testid="forgot-email-input" />
                </div>
                <Button type="submit" className="w-full rounded-sm h-11" disabled={loading || !email} data-testid="forgot-submit-btn">
                    {loading ? <Loader2 className="w-5 h-5 animate-spin" /> : 'Send reset link'}
                </Button>
            </form>
            <p className="text-center text-muted-foreground mt-8">
                Remembered it? <Link to="/login" className="text-foreground font-medium hover:underline">Sign in</Link>
            </p>
        </Shell>
    );
}

export function ResetPasswordPage() {
    const [params] = useSearchParams();
    const navigate = useNavigate();
    const token = params.get('token') || '';
    const [password, setPassword] = useState('');
    const [confirm, setConfirm] = useState('');
    const [loading, setLoading] = useState(false);

    const submit = async (e) => {
        e.preventDefault();
        if (password.length < 6) { toast.error('Password must be at least 6 characters'); return; }
        if (password !== confirm) { toast.error('Passwords do not match'); return; }
        setLoading(true);
        try {
            const res = await axios.post(`${API}/auth/reset-password`, { token, password });
            toast.success(res.data.message || 'Password updated');
            navigate('/login');
        } catch (error) {
            toast.error(apiError(error, 'Could not reset your password'));
        } finally {
            setLoading(false);
        }
    };

    if (!token) {
        return (
            <Shell title="Invalid link" subtitle="This reset link is missing its token.">
                <Link to="/forgot-password" className="text-primary underline">Request a new link</Link>
            </Shell>
        );
    }

    return (
        <Shell title="Choose a new password" subtitle="Use at least 6 characters.">
            <form onSubmit={submit} className="space-y-6">
                <div className="space-y-2">
                    <Label htmlFor="password">New password</Label>
                    <PasswordInput id="password" value={password} onChange={(e) => setPassword(e.target.value)}
                        className="rounded-sm h-11" data-testid="reset-password-input" />
                </div>
                <div className="space-y-2">
                    <Label htmlFor="confirm">Confirm password</Label>
                    <PasswordInput id="confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)}
                        className="rounded-sm h-11" />
                </div>
                <Button type="submit" className="w-full rounded-sm h-11" disabled={loading} data-testid="reset-submit-btn">
                    {loading ? <Loader2 className="w-5 h-5 animate-spin" /> : <><KeyRound className="w-4 h-4 mr-2" />Update password</>}
                </Button>
            </form>
        </Shell>
    );
}

