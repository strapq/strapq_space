import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';
import { toast } from 'sonner';
import {
    Wallet, Copy, ArrowDownToLine, ArrowUpFromLine,
    AlertTriangle, CheckCircle2, Loader2, RefreshCw,
    CreditCard, Building2, ShieldAlert, Info,
    Landmark, Banknote
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function WalletPage() {
    const { user } = useAuth();
    const [walletData, setWalletData] = useState(null);
    const [bankDetails, setBankDetails] = useState(null);
    const [loading, setLoading] = useState(true);
    const [withdrawing, setWithdrawing] = useState(false);
    const [savingBank, setSavingBank] = useState(false);
    const [showBankForm, setShowBankForm] = useState(false);
    const [withdrawAmount, setWithdrawAmount] = useState('');
    const [bankForm, setBankForm] = useState({
        bank_name: '',
        account_number: '',
        account_name: '',
    });

    const fetchData = useCallback(async () => {
        try {
            const [walletRes, bankRes] = await Promise.all([
                axios.get(`${API}/wallet/balance`),
                axios.get(`${API}/wallet/bank-details`).catch(() => ({ data: null })),
            ]);
            setWalletData(walletRes.data);
            if (bankRes.data?.bank_name) {
                setBankDetails(bankRes.data);
                setBankForm(bankRes.data);
            }
        } catch (error) {
            toast.error('Failed to load wallet data');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { fetchData(); }, [fetchData]);

    const copyToClipboard = (text) => {
        navigator.clipboard.writeText(text);
        toast.success('Copied to clipboard');
    };

    const handleWithdraw = async () => {
        const amount = parseFloat(withdrawAmount);
        if (!amount || amount < 100) {
            toast.error('Minimum withdrawal is NGN 100');
            return;
        }
        if (amount > (walletData?.balance || 0)) {
            toast.error('Insufficient balance');
            return;
        }
        setWithdrawing(true);
        try {
            await axios.post(`${API}/wallet/withdraw`, { amount });
            toast.success(`NGN ${amount.toLocaleString()} withdrawal initiated`);
            setWithdrawAmount('');
            fetchData();
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Withdrawal failed');
        } finally {
            setWithdrawing(false);
        }
    };

    const handleSaveBank = async () => {
        if (!bankForm.bank_name || !bankForm.account_number || !bankForm.account_name) {
            toast.error('All bank fields are required');
            return;
        }
        setSavingBank(true);
        try {
            await axios.post(`${API}/wallet/bank-details`, bankForm);
            toast.success('Bank details saved');
            setBankDetails(bankForm);
            setShowBankForm(false);
        } catch (error) {
            toast.error('Failed to save bank details');
        } finally {
            setSavingBank(false);
        }
    };

    if (loading) {
        return (
            <DashboardLayout>
                <div className="flex items-center justify-center h-64">
                    <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
                </div>
            </DashboardLayout>
        );
    }

    const balance = walletData?.balance || 0;
    const debt = walletData?.current_debt || 0;
    const dva = walletData?.dva_details;
    const debtBlocked = walletData?.debt_blocked;
    const walletType = walletData?.wallet_type || 'standard';

    return (
        <DashboardLayout>
            <div className="space-y-6">
                {/* Header */}
                <div className="flex items-center justify-between">
                    <div>
                        <h1 className="font-heading font-bold text-2xl">Wallet</h1>
                        <p className="text-muted-foreground text-sm mt-1">
                            {walletType === 'master' ? 'Master wallet — manages commissions for your fleet' : 'Your StrapQ payment wallet'}
                        </p>
                    </div>
                    <Button variant="outline" size="sm" onClick={fetchData}>
                        <RefreshCw className="w-4 h-4 mr-2" /> Refresh
                    </Button>
                </div>

                {/* Balance Cards Row */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {/* Main Balance */}
                    <Card className="md:col-span-2 relative overflow-hidden">
                        <div className="absolute top-0 right-0 w-32 h-32 bg-gradient-to-br from-primary/10 to-transparent rounded-bl-full" />
                        <CardContent className="pt-6">
                            <div className="flex items-center gap-2 text-muted-foreground text-sm mb-1">
                                <Wallet className="w-4 h-4" />
                                <span>Available Balance</span>
                            </div>
                            <p className="font-heading font-bold text-4xl tracking-tight">
                                <span className="text-xl text-muted-foreground mr-1">NGN</span>
                                {balance.toLocaleString('en-NG', { minimumFractionDigits: 2 })}
                            </p>
                            {walletType === 'master' && (
                                <Badge variant="outline" className="mt-3">
                                    <Building2 className="w-3 h-3 mr-1" /> Master Wallet
                                </Badge>
                            )}
                        </CardContent>
                    </Card>

                    {/* Debt Card */}
                    <Card className={debt > 0 ? 'border-amber-200 bg-amber-50/50' : ''}>
                        <CardContent className="pt-6">
                            <div className="flex items-center gap-2 text-sm mb-1">
                                {debt > 0 ? (
                                    <AlertTriangle className="w-4 h-4 text-amber-500" />
                                ) : (
                                    <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                                )}
                                <span className="text-muted-foreground">Outstanding Debt</span>
                            </div>
                            <p className={`font-heading font-bold text-2xl ${debt > 0 ? 'text-amber-600' : 'text-emerald-600'}`}>
                                NGN {debt.toLocaleString('en-NG', { minimumFractionDigits: 2 })}
                            </p>
                            {debtBlocked && (
                                <Badge variant="destructive" className="mt-2 text-xs">
                                    <ShieldAlert className="w-3 h-3 mr-1" /> Account restricted
                                </Badge>
                            )}
                            {debt > 0 && (
                                <p className="text-xs text-amber-600/70 mt-2">
                                    Deposits will auto-clear debt first
                                </p>
                            )}
                        </CardContent>
                    </Card>
                </div>

                {/* DVA Details */}
                {dva && (
                    <Card>
                        <CardHeader className="pb-3">
                            <CardTitle className="text-base flex items-center gap-2">
                                <Landmark className="w-5 h-5 text-primary" />
                                Your Dedicated Virtual Account (DVA)
                            </CardTitle>
                        </CardHeader>
                        <CardContent>
                            <p className="text-sm text-muted-foreground mb-4">
                                Transfer funds to this account to top up your wallet. Transfers arrive instantly.
                            </p>
                            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                                <div className="bg-muted/50 rounded-lg p-4">
                                    <span className="text-xs text-muted-foreground block mb-1">Bank</span>
                                    <span className="font-semibold text-sm">{dva.bank_name || 'Wema Bank'}</span>
                                </div>
                                <div className="bg-muted/50 rounded-lg p-4">
                                    <span className="text-xs text-muted-foreground block mb-1">Account Number</span>
                                    <div className="flex items-center gap-2">
                                        <span className="font-mono font-bold text-lg tracking-wider">{dva.account_number}</span>
                                        <button
                                            onClick={() => copyToClipboard(dva.account_number)}
                                            className="text-muted-foreground hover:text-primary transition-colors"
                                        >
                                            <Copy className="w-4 h-4" />
                                        </button>
                                    </div>
                                </div>
                                <div className="bg-muted/50 rounded-lg p-4">
                                    <span className="text-xs text-muted-foreground block mb-1">Account Name</span>
                                    <span className="font-semibold text-sm">{dva.account_name}</span>
                                </div>
                            </div>

                            {user?.active_role === 'driver' && balance < 300 && (
                                <div className="mt-4 p-3 bg-amber-50 border border-amber-200 rounded-lg flex items-start gap-2">
                                    <Info className="w-4 h-4 text-amber-500 mt-0.5 shrink-0" />
                                    <p className="text-sm text-amber-700">
                                        <strong>Minimum balance:</strong> Independent drivers need at least NGN 300 to accept jobs.
                                        Transfer to your DVA above to top up.
                                    </p>
                                </div>
                            )}
                            {user?.active_role === 'provider' && balance < 1000 && (
                                <div className="mt-4 p-3 bg-amber-50 border border-amber-200 rounded-lg flex items-start gap-2">
                                    <Info className="w-4 h-4 text-amber-500 mt-0.5 shrink-0" />
                                    <p className="text-sm text-amber-700">
                                        <strong>Minimum balance:</strong> Logistics providers need at least NGN 1,000.
                                        Transfer to your DVA above to top up.
                                    </p>
                                </div>
                            )}
                        </CardContent>
                    </Card>
                )}

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    {/* Withdrawal Section */}
                    <Card>
                        <CardHeader className="pb-3">
                            <CardTitle className="text-base flex items-center gap-2">
                                <ArrowUpFromLine className="w-5 h-5 text-primary" />
                                Withdraw Funds
                            </CardTitle>
                        </CardHeader>
                        <CardContent className="space-y-4">
                            {!bankDetails ? (
                                <div className="text-center py-6">
                                    <CreditCard className="w-8 h-8 text-muted-foreground mx-auto mb-2" />
                                    <p className="text-sm text-muted-foreground mb-3">Add your bank details to withdraw funds</p>
                                    <Button variant="outline" size="sm" onClick={() => setShowBankForm(true)}>
                                        Add Bank Account
                                    </Button>
                                </div>
                            ) : (
                                <>
                                    <div className="bg-muted/50 rounded-lg p-3 flex items-center justify-between">
                                        <div>
                                            <p className="text-xs text-muted-foreground">Withdraw to</p>
                                            <p className="font-semibold text-sm">
                                                {bankDetails.bank_name} - {bankDetails.account_number}
                                            </p>
                                            <p className="text-xs text-muted-foreground">{bankDetails.account_name}</p>
                                        </div>
                                        <Button variant="ghost" size="sm" onClick={() => setShowBankForm(true)}>
                                            Edit
                                        </Button>
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Amount (NGN)</Label>
                                        <div className="flex gap-2">
                                            <Input
                                                type="number"
                                                placeholder="Min 100"
                                                value={withdrawAmount}
                                                onChange={(e) => setWithdrawAmount(e.target.value)}
                                                className="rounded-sm h-11"
                                            />
                                            <Button
                                                onClick={handleWithdraw}
                                                disabled={withdrawing || !withdrawAmount}
                                                className="h-11 px-6"
                                            >
                                                {withdrawing ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Withdraw'}
                                            </Button>
                                        </div>
                                    </div>
                                    <div className="flex gap-2">
                                        {[500, 1000, 5000].map(amt => (
                                            <Button
                                                key={amt}
                                                variant="outline"
                                                size="sm"
                                                onClick={() => setWithdrawAmount(String(amt))}
                                                className="flex-1 text-xs"
                                            >
                                                NGN {amt.toLocaleString()}
                                            </Button>
                                        ))}
                                    </div>
                                </>
                            )}
                        </CardContent>
                    </Card>

                    {/* Commission Info */}
                    <Card>
                        <CardHeader className="pb-3">
                            <CardTitle className="text-base flex items-center gap-2">
                                <Banknote className="w-5 h-5 text-primary" />
                                How Commissions Work
                            </CardTitle>
                        </CardHeader>
                        <CardContent className="space-y-3">
                            <div className="space-y-3 text-sm">
                                <div className="flex items-start gap-3 p-3 bg-muted/50 rounded-lg">
                                    <div className="w-6 h-6 bg-primary/10 rounded-full flex items-center justify-center shrink-0 mt-0.5">
                                        <span className="text-xs font-bold text-primary">1</span>
                                    </div>
                                    <div>
                                        <p className="font-medium">2% commission per delivery</p>
                                        <p className="text-muted-foreground text-xs">Deducted from your wallet balance on delivery confirmation</p>
                                    </div>
                                </div>
                                <div className="flex items-start gap-3 p-3 bg-muted/50 rounded-lg">
                                    <div className="w-6 h-6 bg-primary/10 rounded-full flex items-center justify-center shrink-0 mt-0.5">
                                        <span className="text-xs font-bold text-primary">2</span>
                                    </div>
                                    <div>
                                        <p className="font-medium">Commission deducted within 24hrs</p>
                                        <p className="text-muted-foreground text-xs">StrapQ automatically deducts its share after delivery</p>
                                    </div>
                                </div>
                                <div className="flex items-start gap-3 p-3 bg-muted/50 rounded-lg">
                                    <div className="w-6 h-6 bg-primary/10 rounded-full flex items-center justify-center shrink-0 mt-0.5">
                                        <span className="text-xs font-bold text-primary">3</span>
                                    </div>
                                    <div>
                                        <p className="font-medium">7-day withdrawal window</p>
                                        <p className="text-muted-foreground text-xs">Provider withdraws remaining funds within 7 days</p>
                                    </div>
                                </div>
                            </div>
                        </CardContent>
                    </Card>
                </div>

                {/* Bank Form Dialog */}
                {showBankForm && (
                    <Card className="border-primary/20">
                        <CardHeader className="pb-3">
                            <CardTitle className="text-base">Bank Account Details</CardTitle>
                        </CardHeader>
                        <CardContent className="space-y-4">
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                                <div className="space-y-2">
                                    <Label>Bank Name</Label>
                                    <Input
                                        placeholder="e.g. Access Bank"
                                        value={bankForm.bank_name}
                                        onChange={(e) => setBankForm({ ...bankForm, bank_name: e.target.value })}
                                        className="rounded-sm h-11"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label>Account Number</Label>
                                    <Input
                                        placeholder="10 digit account number"
                                        value={bankForm.account_number}
                                        onChange={(e) => setBankForm({ ...bankForm, account_number: e.target.value })}
                                        className="rounded-sm h-11"
                                        maxLength={10}
                                    />
                                </div>
                            </div>
                            <div className="space-y-2">
                                <Label>Account Name</Label>
                                <Input
                                    placeholder="As shown on your bank statement"
                                    value={bankForm.account_name}
                                    onChange={(e) => setBankForm({ ...bankForm, account_name: e.target.value })}
                                    className="rounded-sm h-11"
                                />
                            </div>
                            <div className="flex gap-2 justify-end">
                                <Button variant="outline" onClick={() => setShowBankForm(false)}>Cancel</Button>
                                <Button onClick={handleSaveBank} disabled={savingBank}>
                                    {savingBank ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Save Bank Details'}
                                </Button>
                            </div>
                        </CardContent>
                    </Card>
                )}
            </div>
        </DashboardLayout>
    );
}
