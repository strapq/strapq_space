import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { toast } from 'sonner';
import { Package, ArrowRight, Loader2 } from 'lucide-react';

export default function RegisterPage() {
    const [formData, setFormData] = useState({
        full_name: '',
        email: '',
        phone: '',
        business_name: '',
        password: '',
        confirm_password: ''
    });
    const [loading, setLoading] = useState(false);
    const { register } = useAuth();
    const navigate = useNavigate();

    const handleChange = (e) => {
        setFormData({ ...formData, [e.target.name]: e.target.value });
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        
        if (!formData.full_name || !formData.email || !formData.phone || !formData.password) {
            toast.error('Please fill in all required fields');
            return;
        }

        if (formData.password !== formData.confirm_password) {
            toast.error('Passwords do not match');
            return;
        }

        if (formData.password.length < 6) {
            toast.error('Password must be at least 6 characters');
            return;
        }

        setLoading(true);
        try {
            const { confirm_password, ...registerData } = formData;
            await register(registerData);
            toast.success('Account created successfully!');
            navigate('/dashboard');
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Registration failed');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="min-h-screen flex">
            {/* Left Panel - Image */}
            <div className="hidden lg:block flex-1 relative bg-emerald-900">
                <img 
                    src="https://images.pexels.com/photos/2804929/pexels-photo-2804929.jpeg?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940"
                    alt="Delivery fleet"
                    className="absolute inset-0 w-full h-full object-cover opacity-40"
                />
                <div className="absolute inset-0 flex items-center justify-center p-12">
                    <div className="text-center text-white">
                        <h2 className="font-heading font-bold text-4xl mb-4">Join the Grid</h2>
                        <p className="opacity-80 max-w-md">
                            Whether you need to move goods or have assets to offer, strapQ connects you to the right partners.
                        </p>
                    </div>
                </div>
            </div>

            {/* Right Panel - Form */}
            <div className="flex-1 flex items-center justify-center p-8 overflow-y-auto">
                <div className="w-full max-w-md py-8">
                    <Link to="/" className="flex items-center gap-2 mb-12" data-testid="register-logo">
                        <div className="w-10 h-10 bg-primary rounded-sm flex items-center justify-center">
                            <Package className="w-6 h-6 text-primary-foreground" />
                        </div>
                        <span className="font-heading font-bold text-2xl tracking-tight">strapQ</span>
                    </Link>

                    <h1 className="font-heading font-bold text-3xl mb-2">Create your account</h1>
                    <p className="text-muted-foreground mb-8">Start moving goods or earning from your assets</p>

                    <form onSubmit={handleSubmit} className="space-y-5">
                        <div className="space-y-2">
                            <Label htmlFor="full_name">Full Name *</Label>
                            <Input
                                id="full_name"
                                name="full_name"
                                placeholder="John Doe"
                                value={formData.full_name}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                                data-testid="register-name-input"
                            />
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="email">Email *</Label>
                            <Input
                                id="email"
                                name="email"
                                type="email"
                                placeholder="you@business.com"
                                value={formData.email}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                                data-testid="register-email-input"
                            />
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="phone">Phone Number *</Label>
                            <Input
                                id="phone"
                                name="phone"
                                placeholder="+234 800 000 0000"
                                value={formData.phone}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                                data-testid="register-phone-input"
                            />
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="business_name">Business Name (Optional)</Label>
                            <Input
                                id="business_name"
                                name="business_name"
                                placeholder="Your Company Ltd"
                                value={formData.business_name}
                                onChange={handleChange}
                                className="rounded-sm h-11"
                                data-testid="register-business-input"
                            />
                        </div>

                        <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-2">
                                <Label htmlFor="password">Password *</Label>
                                <Input
                                    id="password"
                                    name="password"
                                    type="password"
                                    placeholder="••••••••"
                                    value={formData.password}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                    data-testid="register-password-input"
                                />
                            </div>
                            <div className="space-y-2">
                                <Label htmlFor="confirm_password">Confirm *</Label>
                                <Input
                                    id="confirm_password"
                                    name="confirm_password"
                                    type="password"
                                    placeholder="••••••••"
                                    value={formData.confirm_password}
                                    onChange={handleChange}
                                    className="rounded-sm h-11"
                                    data-testid="register-confirm-password-input"
                                />
                            </div>
                        </div>

                        <Button 
                            type="submit" 
                            className="w-full rounded-sm h-11" 
                            disabled={loading}
                            data-testid="register-submit-btn"
                        >
                            {loading ? (
                                <Loader2 className="w-5 h-5 animate-spin" />
                            ) : (
                                <>Create Account <ArrowRight className="w-4 h-4 ml-2" /></>
                            )}
                        </Button>
                    </form>

                    <p className="text-center text-muted-foreground mt-8">
                        Already have an account?{' '}
                        <Link to="/login" className="text-foreground font-medium hover:underline" data-testid="register-login-link">
                            Sign in
                        </Link>
                    </p>
                </div>
            </div>
        </div>
    );
}
