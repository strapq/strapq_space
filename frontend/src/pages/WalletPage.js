import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { toast } from 'sonner';
import {
    Wallet, Copy, ArrowDownToLine, ArrowUpFromLine,
    AlertTriangle, CheckCircle2, Loader2, RefreshCw,
    CreditCard, Building2, ShieldAlert, Info,
    Landmark, Banknote, Plus, History, Clock, XCircle
} from 'lucide-react';
import { apiError } from '@/lib/apiError';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const MIN_WITHDRAWAL = 500;   // mirrors routers/wallet.py
const MIN_TOPUP = 100;
const CREDIT_TYPES = new Set(['topup', 'dva_deposit', 'withdrawal_refund', 'credit', 'refund', 'earning', 'payout',
    'commission_refund', 'storage_rent_income']);

const TX_LABELS = {
    topup: 'Card top-up',
    dva_deposit: 'Bank transfer deposit',
    withdrawal: 'Withdrawal',
    withdrawal_refund: 'Withdrawal reversed',
    commission_deduct: 'Commission',
    debt_recovery: 'Debt recovery',
    debit: 'Debit',
    storage_subscription: 'Storage subscription',
    commission_refund: 'Commission refunded',
    storage_rent_payment: 'Storage rent paid',
    storage_rent_income: 'Storage rent received',
};

const naira = (n) => (Number(n) || 0).toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function WalletPage() {
    const { user } = useAuth();
    const [walletData, setWalletData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [withdrawing, setWithdrawing] = useState(false);
    const [savingBank, setSavingBank] = useState(false);
    const [showBankForm, setShowBankForm] = useState(false);
    const [withdrawAmount, setWithdrawAmount] = useState('');
    const [banks, setBanks] = useState([]);
    const [banksLoading, setBanksLoading] = useState(false);
    const [bankForm, setBankForm] = useState({ bank_code: '', account_number: '' });
    const [topupOpen, setTopupOpen] = useState(false);
    const [topupAmount, setTopupAmount] = useState('');
    const [toppingUp, setToppingUp] = useState(false);
    const [creatingDva, setCreatingDva] = useState(false);

    // Personal bank account number (Paystack DVA) — transfers to it top up the wallet
    const createDva = async () => {
        setCreatingDva(true);
        try {
            await axios.post(`${API}/wallet/dva`);
            toast.success('Your strapQ account number is ready');
            fetchData();
        } catch (error) {
            toast.error(apiError(error, 'Could not create your account number'));
        } finally {
            setCreatingDva(false);
        }
    };

    const fetchData = useCallback(async () => {
        try {
            const res = await axios.get(`${API}/wallet`);
            setWalletData(res.data);
        } catch (error) {
            toast.error('Failed to load wallet data');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { fetchData(); }, [fetchData]);

    // Bank list is only needed when the form opens (Paystack list, cached server-side)
    useEffect(() => {
        if (!showBankForm || banks.length) return;
        setBanksLoading(true);
        axios.get(`${API}/wallet/banks`)
            .then((r) => setBanks(r.data.banks || []))
            .catch((e) => toast.error(apiError(e, 'Could not load banks')))
            .finally(() => setBanksLoading(false));
    }, [showBankForm, banks.length]);

    const copyToClipboard = (text) => {
        navigator.clipboard.writeText(text);
        toast.success('Copied to clipboard');
    };

    const balance = walletData?.balance || 0;
    const available = walletData?.available_balance ?? balance;
    const minBalance = walletData?.min_wallet_balance || 0;
    const debt = walletData?.current_debt || 0;
    const dva = walletData?.dva_details;
    const bankDetails = walletData?.bank_details;
    const debtBlocked = walletData?.debt_blocked;
    const walletType = walletData?.wallet_type || 'standard';
    const transactions = walletData?.transactions || [];

    const handleWithdraw = async () => {
        const amount = parseFloat(withdrawAmount);
        if (!amount || amount < MIN_WITHDRAWAL) {
            toast.error(`Minimum withdrawal is NGN ${MIN_WITHDRAWAL.toLocaleString()}`);
            return;
        }
        if (amount > available) {
            toast.error(`You can withdraw up to NGN ${naira(available)}`);
            return;
        }
        setWithdrawing(true);
        try {
            await axios.post(`${API}/wallet/withdraw`, { amount });
            toast.success(`NGN ${amount.toLocaleString()} withdrawal initiated`);
            setWithdrawAmount('');
            fetchData();
        } catch (error) {
            toast.error(apiError(error, 'Withdrawal failed'));
        } finally {
            setWithdrawing(false);
        }
    };

    const handleSaveBank = async () => {
        if (!bankForm.bank_code || !/^\d{10}$/.test(bankForm.account_number)) {
            toast.error('Choose your bank and enter your 10-digit account number');
            return;
        }
        setSavingBank(true);
        try {
            const res = await axios.post(`${API}/wallet/bank-details`, bankForm);
            toast.success(`Verified: ${res.data.account_name}`);
            setShowBankForm(false);
            fetchData();
        } catch (error) {
            toast.error(apiError(error, 'Could not verify that account'));
        } finally {
            setSavingBank(false);
        }
    };

    const handleTopup = async () => {
        const amount = parseFloat(topupAmount);
        if (!amount || amount < MIN_TOPUP) {
            toast.error(`Minimum top-up is NGN ${MIN_TOPUP}`);
            return;
        }
        setToppingUp(true);
        try {
            const res = await axios.post(`${API}/wallet/topup`, { amount });
            window.location.href = res.data.authorization_url;   // Paystack → /wallet/callback
        } catch (error) {
            toast.error(apiError(error, 'Could not start top-up'));
            setToppingUp(false);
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

                {debtBlocked && (
                    <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
                        <ShieldAlert className="w-5 h-5 mt-0.5 shrink-0" />
                        <div>
                            <p className="font-medium">Your account is restricted until your debt is cleared.</p>
                            <p className="text-red-700/80">Top up or transfer to your DVA — deposits clear debt first. New jobs and withdrawals are paused.</p>
                        </div>
                    </div>
                )}

                {/* Balance Cards Row */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {/* Main Balance */}
                    <Card className="md:col-span-2 relative overflow-hidden">
                        <div className="absolute top-0 right-0 w-40 h-40 bg-gradient-to-br from-primary/15 to-transparent rounded-bl-full pointer-events-none" />
                        <CardContent className="pt-6">
                            <div className="flex items-start justify-between gap-4">
                                <div>
                                    <div className="flex items-center gap-2 text-muted-foreground text-sm mb-1">
                                        <Wallet className="w-4 h-4" />
                                        <span>Wallet Balance</span>
                                    </div>
                                    <p className="font-heading font-bold text-4xl tracking-tight" data-testid="wallet-balance">
                                        <span className="text-xl text-muted-foreground mr-1">NGN</span>
                                        {naira(balance)}
                                    </p>
                                    <p className="text-sm text-muted-foreground mt-2">
                                        Withdrawable: <span className="font-semibold text-foreground">NGN {naira(available)}</span>
                                        {minBalance > 0 && <span className="text-xs"> · NGN {naira(minBalance)} kept as minimum balance</span>}
                                    </p>
                                    {walletType === 'master' && (
                                        <Badge variant="outline" className="mt-3">
                                            <Building2 className="w-3 h-3 mr-1" /> Master Wallet
                                        </Badge>
                                    )}
                                </div>
                                <Button onClick={() => setTopupOpen(true)} className="shrink-0 rounded-sm" data-testid="topup-btn">
                                    <Plus className="w-4 h-4 mr-1" /> Top up
                                </Button>
                            </div>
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
                                NGN {naira(debt)}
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

                {!dva && (
                    <Card data-testid="dva-missing">
                        <CardContent className="pt-6 flex flex-wrap items-center justify-between gap-3">
                            <div className="flex gap-3">
                                <Landmark className="w-5 h-5 text-primary mt-0.5" />
                                <div className="text-sm">
                                    <p className="font-medium">Get your strapQ account number</p>
                                    <p className="text-muted-foreground">A personal bank account (via Paystack) — any transfer to it tops up your wallet instantly.</p>
                                </div>
                            </div>
                            <Button onClick={createDva} disabled={creatingDva} className="rounded-sm" data-testid="create-dva-btn">
                                {creatingDva ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : null}Create account number
                            </Button>
                        </CardContent>
                    </Card>
                )}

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
                                    <Button variant="outline" size="sm" onClick={() => setShowBankForm(true)} data-testid="add-bank-btn">
                                        Add Bank Account
                                    </Button>
                                </div>
                            ) : (
                                <>
                                    <div className="bg-muted/50 rounded-lg p-3 flex items-center justify-between">
                                        <div>
                                            <p className="text-xs text-muted-foreground">Withdraw to</p>
                                            <p className="font-semibold text-sm">
                                                {bankDetails.bank_name || 'Bank'} - {bankDetails.account_number}
                                            </p>
                                            <p className="text-xs text-muted-foreground">{bankDetails.account_name}</p>
                                        </div>
                                        <Button variant="ghost" size="sm" onClick={() => {
                                            setBankForm({ bank_code: bankDetails.bank_code || '', account_number: bankDetails.account_number || '' });
                                            setShowBankForm(true);
                                        }}>
                                            Edit
                                        </Button>
                                    </div>
                                    <div className="space-y-2">
                                        <Label>Amount (NGN)</Label>
                                        <div className="flex gap-2">
                                            <Input
                                                type="number"
                                                placeholder={`Min ${MIN_WITHDRAWAL}`}
                                                value={withdrawAmount}
                                                onChange={(e) => setWithdrawAmount(e.target.value)}
                                                className="rounded-sm h-11"
                                                disabled={debtBlocked}
                                                data-testid="withdraw-amount"
                                            />
                                            <Button
                                                onClick={handleWithdraw}
                                                disabled={withdrawing || !withdrawAmount || debtBlocked}
                                                className="h-11 px-6"
                                                data-testid="withdraw-btn"
                                            >
                                                {withdrawing ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Withdraw'}
                                            </Button>
                                        </div>
                                        <p className="text-xs text-muted-foreground">Up to NGN {naira(available)} available</p>
                                    </div>
                                    <div className="flex gap-2">
                                        {[500, 1000, 5000].map(amt => (
                                            <Button
                                                key={amt}
                                                variant="outline"
                                                size="sm"
                                                onClick={() => setWithdrawAmount(String(amt))}
                                                className="flex-1 text-xs"
                                                disabled={debtBlocked || amt > available}
                                            >
                                                NGN {amt.toLocaleString()}
                                            </Button>
                                        ))}
                                        <Button
                                            variant="outline"
                                            size="sm"
                                            onClick={() => setWithdrawAmount(String(Math.floor(available)))}
                                            className="flex-1 text-xs"
                                            disabled={debtBlocked || available < MIN_WITHDRAWAL}
                                        >
                                            Max
                                        </Button>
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

                {/* Transactions */}
                <Card>
                    <CardHeader className="pb-3">
                        <CardTitle className="text-base flex items-center gap-2">
                            <History className="w-5 h-5 text-primary" />
                            Recent Transactions
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        {transactions.length === 0 ? (
                            <p className="text-sm text-muted-foreground text-center py-6">No transactions yet.</p>
                        ) : (
                            <div className="divide-y" data-testid="wallet-transactions">
                                {transactions.map((t) => {
                                    const credit = CREDIT_TYPES.has(t.type);
                                    const status = t.status || 'success';
                                    return (
                                        <div key={t.id} className="flex items-center gap-3 py-3">
                                            <div className={`w-9 h-9 rounded-full flex items-center justify-center shrink-0 ${credit ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-600'}`}>
                                                {credit ? <ArrowDownToLine className="w-4 h-4" /> : <ArrowUpFromLine className="w-4 h-4" />}
                                            </div>
                                            <div className="flex-1 min-w-0">
                                                <p className="text-sm font-medium truncate">{t.description || TX_LABELS[t.type] || t.type}</p>
                                                <p className="text-xs text-muted-foreground">
                                                    {t.created_at ? new Date(t.created_at).toLocaleString() : ''}
                                                    {t.reference && <span className="font-mono"> · {t.reference}</span>}
                                                </p>
                                            </div>
                                            <div className="text-right">
                                                <p className={`text-sm font-semibold ${credit ? 'text-emerald-600' : ''}`}>
                                                    {credit ? '+' : '−'}NGN {naira(Math.abs(t.amount))}
                                                </p>
                                                {status !== 'success' && status !== 'completed' && (
                                                    <span className={`inline-flex items-center gap-1 text-[11px] ${status === 'failed' || status === 'reversed' ? 'text-red-600' : 'text-amber-600'}`}>
                                                        {status === 'failed' || status === 'reversed' ? <XCircle className="w-3 h-3" /> : <Clock className="w-3 h-3" />}
                                                        {status}
                                                    </span>
                                                )}
                                            </div>
                                        </div>
                                    );
                                })}
                            </div>
                        )}
                    </CardContent>
                </Card>

                {/* Bank Form Dialog */}
                <Dialog open={showBankForm} onOpenChange={setShowBankForm}>
                    <DialogContent className="max-w-md">
                        <DialogHeader>
                            <DialogTitle>Bank Account Details</DialogTitle>
                            <DialogDescription>
                                We verify the account with your bank and use the registered account name.
                            </DialogDescription>
                        </DialogHeader>
                        <div className="space-y-4">
                            <div className="space-y-2">
                                <Label>Bank</Label>
                                <Select value={bankForm.bank_code} onValueChange={(v) => setBankForm({ ...bankForm, bank_code: v })}>
                                    <SelectTrigger className="rounded-sm h-11" data-testid="bank-select">
                                        <SelectValue placeholder={banksLoading ? 'Loading banks…' : 'Choose your bank'} />
                                    </SelectTrigger>
                                    <SelectContent className="max-h-72">
                                        {banks.map((b) => (
                                            <SelectItem key={b.code} value={b.code}>{b.name}</SelectItem>
                                        ))}
                                    </SelectContent>
                                </Select>
                            </div>
                            <div className="space-y-2">
                                <Label>Account Number</Label>
                                <Input
                                    placeholder="10 digit account number"
                                    inputMode="numeric"
                                    value={bankForm.account_number}
                                    onChange={(e) => setBankForm({ ...bankForm, account_number: e.target.value.replace(/\D/g, '') })}
                                    className="rounded-sm h-11 font-mono tracking-wider"
                                    maxLength={10}
                                    data-testid="bank-account-number"
                                />
                            </div>
                        </div>
                        <DialogFooter>
                            <Button variant="outline" onClick={() => setShowBankForm(false)}>Cancel</Button>
                            <Button onClick={handleSaveBank} disabled={savingBank || !bankForm.bank_code || bankForm.account_number.length !== 10} data-testid="save-bank-btn">
                                {savingBank ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Verify & Save'}
                            </Button>
                        </DialogFooter>
                    </DialogContent>
                </Dialog>

                {/* Top-up Dialog */}
                <Dialog open={topupOpen} onOpenChange={setTopupOpen}>
                    <DialogContent className="max-w-sm">
                        <DialogHeader>
                            <DialogTitle>Top up wallet</DialogTitle>
                            <DialogDescription>
                                Pay securely with Paystack. {debt > 0 && 'Outstanding debt is cleared first.'}
                            </DialogDescription>
                        </DialogHeader>
                        <div className="space-y-3">
                            <Input
                                type="number"
                                placeholder={`Amount (min ${MIN_TOPUP})`}
                                value={topupAmount}
                                onChange={(e) => setTopupAmount(e.target.value)}
                                className="rounded-sm h-12 text-lg"
                                autoFocus
                                data-testid="topup-amount"
                            />
                            <div className="flex gap-2">
                                {[1000, 5000, 10000].map((amt) => (
                                    <Button key={amt} variant="outline" size="sm" className="flex-1 text-xs" onClick={() => setTopupAmount(String(amt))}>
                                        NGN {amt.toLocaleString()}
                                    </Button>
                                ))}
                            </div>
                        </div>
                        <DialogFooter>
                            <Button variant="outline" onClick={() => setTopupOpen(false)}>Cancel</Button>
                            <Button onClick={handleTopup} disabled={toppingUp || !topupAmount} data-testid="topup-continue-btn">
                                {toppingUp ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Continue to payment'}
                            </Button>
                        </DialogFooter>
                    </DialogContent>
                </Dialog>
            </div>
        </DashboardLayout>
    );
}
