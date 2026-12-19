import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { PasswordInput } from '@/components/PasswordInput';
import { Label } from '@/components/ui/label';
import { toast } from 'sonner';
import { Package, ArrowRight, Loader2 } from 'lucide-react';
import { afterLoginPath } from '@/lib/nextPath';
import { apiError } from '@/lib/apiError';

export default function LoginPage() {
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [loading, setLoading] = useState(false);
    const { login } = useAuth();
    const navigate = useNavigate();

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!email || !password) {
            toast.error('Please fill in all fields');
            return;
        }

        setLoading(true);
        try {
            await login(email, password);
            toast.success('Welcome back!');
            navigate(afterLoginPath());
        } catch (error) {
            toast.error(apiError(error, 'Login failed'));
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="min-h-screen flex">
            {/* Left Panel - Form */}
            <div className="flex-1 flex items-center justify-center p-8">
                <div className="w-full max-w-md">
                    <Link to="/" className="flex items-center gap-2 mb-12" data-testid="login-logo">
                        <div className="w-10 h-10 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-6 h-6 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-2xl tracking-tight">strapQ</span>
                    </Link>

                    <h1 className="font-heading font-bold text-3xl mb-2">Welcome back</h1>
                    <p className="text-muted-foreground mb-8">Sign in to your account to continue</p>

                    <form onSubmit={handleSubmit} className="space-y-6">
                        <div className="space-y-2">
                            <Label htmlFor="email">Email or phone number</Label>
                            <Input
                                id="email"
                                type="text"
                                autoComplete="username"
                                placeholder="you@business.com or 0803 123 4567"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                className="rounded-sm h-11"
                                data-testid="login-email-input"
                            />
                        </div>

                        <div className="space-y-2">
                            <div className="flex items-center justify-between">
                                <Label htmlFor="password">Password</Label>
                                <Link to="/forgot-password" className="text-xs text-primary hover:underline" data-testid="forgot-password-link">
                                    Forgot password?
                                </Link>
                            </div>
                            <PasswordInput
                                id="password"
                                placeholder="••••••••"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                className="rounded-sm h-11"
                                data-testid="login-password-input"
                            />
                        </div>

                        <Button 
                            type="submit" 
                            className="w-full rounded-sm h-11" 
                            disabled={loading}
                            data-testid="login-submit-btn"
                        >
                            {loading ? (
                                <Loader2 className="w-5 h-5 animate-spin" />
                            ) : (
                                <>Sign In <ArrowRight className="w-4 h-4 ml-2" /></>
                            )}
                        </Button>
                    </form>

                    <p className="text-center text-muted-foreground mt-8">
                        Don't have an account?{' '}
                        <Link to="/register" className="text-foreground font-medium hover:underline" data-testid="login-register-link">
                            Create account
                        </Link>
                    </p>
                </div>
            </div>

            {/* Right Panel - Image */}
            <div className="hidden lg:block flex-1 relative bg-primary">
                <img 
                    src="https://images.unsplash.com/photo-1681514583222-0579e6835666?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1MDZ8MHwxfHNlYXJjaHwxfHxtb2Rlcm4lMjBsb2dpc3RpY3MlMjB3YXJlaG91c2UlMjBkcm9uZSUyMGRlbGl2ZXJ5JTIwdHJ1Y2t8ZW58MHx8fHwxNzc0MDIwNzA5fDA&ixlib=rb-4.1.0&q=85"
                    alt="Logistics fleet"
                    className="absolute inset-0 w-full h-full object-cover opacity-30"
                />
                <div className="absolute inset-0 flex items-center justify-center p-12">
                    <div className="text-center text-white">
                        <h2 className="font-heading font-bold text-4xl mb-4">Move Smarter.<br/>Earn More.</h2>
                        <p className="opacity-80 max-w-md">
                            Join 500+ assets and businesses on Nigeria's intelligent logistics network.
                        </p>
                    </div>
                </div>
            </div>
        </div>
    );
}
