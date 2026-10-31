import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { 
    Package, 
    Truck, 
    Warehouse, 
    ArrowRight, 
    Plus,
    Trash2,
    Loader2,
    CheckCircle2,
    Shield,
    Zap,
    CreditCard,
    Star,
    MapPin,
    Sparkles
} from 'lucide-react';
import { toast } from 'sonner';
import { DriverRecommendationList, DriverOffersPanel } from '@/components/orders/DriverRecommendations';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// ── Unit Groups for Item Quantity ─────────────────────────────────────────
const UNIT_GROUPS = [
    { group: 'Weight',    units: ['kg', 'metric tonne (MT)', 'g', 'lb'] },
    { group: 'Volume',    units: ['litre', 'gallon', 'cubic metre (m³)', 'fluid ounce (fl oz)', 'millilitre (ml)'] },
    { group: 'Pack / Count', units: ['bag', 'basket', 'crate', 'carton', 'pack', 'bundle', 'tuber', 'piece', 'can', 'pouch', 'unit', 'roll', 'bale'] },
    { group: 'Food Service', units: ['portion', 'plate', 'bowl', 'serving', 'loaf', 'slice'] },
];
const ALL_PRESET_UNITS = UNIT_GROUPS.flatMap(g => g.units);

function UnitComboSelect({ value, onChange }) {
    const [open, setOpen] = useState(false);
    const [search, setSearch] = useState('');
    const isCustom = value && !ALL_PRESET_UNITS.includes(value);
    const filtered = search
        ? UNIT_GROUPS.map(g => ({ ...g, units: g.units.filter(u => u.toLowerCase().includes(search.toLowerCase())) })).filter(g => g.units.length > 0)
        : UNIT_GROUPS;

    return (
        <div className="relative">
            <button type="button" onClick={() => setOpen(o => !o)}
                className="flex items-center justify-between w-full h-10 rounded-sm border border-input bg-background px-3 text-sm hover:border-primary/50 focus:outline-none focus:ring-2 focus:ring-ring">
                <span className={value ? '' : 'text-muted-foreground'}>{value || 'Unit'}</span>
                <svg className="w-3 h-3 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7"/></svg>
            </button>
            {open && (
                <div className="absolute z-50 top-full left-0 right-0 mt-1 bg-card border rounded-sm shadow-xl max-h-72 overflow-y-auto">
                    <div className="p-2 sticky top-0 bg-card border-b">
                        <input autoFocus className="w-full text-sm border border-input rounded-sm px-2 py-1.5 focus:outline-none"
                            placeholder="Search or type custom unit…" value={search}
                            onChange={e => setSearch(e.target.value)}
                            onKeyDown={e => {
                                if (e.key === 'Enter' && search.trim()) {
                                    onChange(search.trim()); setSearch(''); setOpen(false);
                                }
                            }} />
                    </div>
                    {search && !ALL_PRESET_UNITS.some(u => u.toLowerCase() === search.toLowerCase()) && (
                        <button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-accent border-b"
                            onClick={() => { onChange(search.trim()); setSearch(''); setOpen(false); }}>
                            + Use "{search}" as custom unit
                        </button>
                    )}
                    {filtered.map(({ group, units }) => (
                        <div key={group}>
                            <div className="px-3 py-1 text-xs font-semibold text-muted-foreground uppercase tracking-wide bg-muted/40">{group}</div>
                            {units.map(u => (
                                <button key={u} type="button"
                                    className={`w-full text-left px-3 py-2 text-sm hover:bg-accent ${value === u ? 'bg-primary/5 text-primary font-medium' : ''}`}
                                    onClick={() => { onChange(u); setSearch(''); setOpen(false); }}>
                                    {u}
                                </button>
                            ))}
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}

const formatNaira = (amount) => {
    return new Intl.NumberFormat('en-NG', {
        style: 'currency',
        currency: 'NGN',
        minimumFractionDigits: 0
    }).format(amount);
};

export default function NewOrderPage() {
    const navigate = useNavigate();
    const { user } = useAuth();
    const [step, setStep] = useState(1);
    const [loading, setLoading] = useState(false);
    const [matchLoading, setMatchLoading] = useState(false);
    const [paymentLoading, setPaymentLoading] = useState(false);
    const [matches, setMatches] = useState([]);
    const [selectedMatch, setSelectedMatch] = useState(null);
    const [createdOrder, setCreatedOrder] = useState(null);
    // Delivery: top-3 driver recommendations in the pickup city
    const [matchMeta, setMatchMeta] = useState(null);          // { type, city, target }
    const [excludedDrivers, setExcludedDrivers] = useState([]); // removed by the merchant
    const [removingDriverId, setRemovingDriverId] = useState(null);
    const [dispatching, setDispatching] = useState(false);
    const isDeliveryFlow = matchMeta?.type === 'driver_scored';

    const [formData, setFormData] = useState({
        order_type: 'delivery',
        items: [{ name: '', quantity: 1, unit: 'kg', requires_refrigeration: false }],
        pickup_location: { address: '', city: '', state: '', lat: 6.5244, lng: 3.3792 },
        delivery_location: { address: '', city: '', state: '', lat: 9.0820, lng: 8.6753 },
        storage_duration_days: 1,
        slots_needed: 1,
        storage_category: '',  // agricultural / non_agricultural
        perishable_type: '',   // perishable / non_perishable
        notes: '',
        payment_method: 'transfer',  // cash | transfer | online
        payment_bearer: 'sender',    // sender | recipient
        recipient_name: '',          // who receives the goods (gets the delivery code)
        recipient_phone: '',
        recipient_email: '',
    });

    // Blank recipient fields → null (the API validates email format)
    const orderPayload = () => ({
        ...formData,
        recipient_name: (formData.recipient_name || '').trim() || null,
        recipient_phone: (formData.recipient_phone || '').trim() || null,
        recipient_email: (formData.recipient_email || '').trim() || null,
    });
    
    const [slotReference, setSlotReference] = useState(null);
    const [recommendations, setRecommendations] = useState([]);
    const [recommendationsLoading, setRecommendationsLoading] = useState(false);
    const [matrixItems, setMatrixItems] = useState([]);
    const [selectedItem, setSelectedItem] = useState(null);
    const [visualProxy, setVisualProxy] = useState(null);
    
    const VISUAL_PROXY_OPTIONS = [
        { label: "Half the size of a rice bag", slot_value: 0.25, items_per_slot: 4 },
        { label: "Exactly the same size as a rice bag", slot_value: 0.5, items_per_slot: 2 },
        { label: "Twice as big as a rice bag", slot_value: 1.0, items_per_slot: 1 },
        { label: "Five times as big as a rice bag", slot_value: 2.5, items_per_slot: 0.4 },
    ];

    const addItem = () => {
        setFormData({
            ...formData,
            items: [...formData.items, { name: '', quantity: 1, unit: 'kg', requires_refrigeration: false }]
        });
    };

    const removeItem = (index) => {
        if (formData.items.length === 1) return;
        setFormData({
            ...formData,
            items: formData.items.filter((_, i) => i !== index)
        });
    };

    const updateItem = (index, field, value) => {
        const newItems = [...formData.items];
        newItems[index][field] = value;
        setFormData({ ...formData, items: newItems });
    };

    // Fetch slot reference when category is selected
    const fetchSlotReference = async (storageCategory, perishableType) => {
        if (!storageCategory || !perishableType) {
            setSlotReference(null);
            setRecommendations([]);
            setMatrixItems([]);
            setSelectedItem(null);
            return;
        }
        try {
            // Fetch full matrix with items
            const matrixResponse = await axios.get(`${API}/slots/matrix`, {
                params: { storage_category: storageCategory, perishable_type: perishableType }
            });
            setMatrixItems(matrixResponse.data.items || []);
            
            // Set default slot reference
            const refResponse = await axios.get(`${API}/slots/reference`, {
                params: { storage_category: storageCategory, perishable_type: perishableType }
            });
            setSlotReference(refResponse.data);
            
            // Fetch smart recommendations
            fetchRecommendations(storageCategory, perishableType);
        } catch (error) {
            console.error('Failed to fetch slot reference:', error);
        }
    };

    // Handle item selection from matrix
    const handleItemSelect = (item) => {
        setSelectedItem(item);
        setVisualProxy(null);
    };

    // Handle visual proxy selection for unlisted items
    const handleVisualProxySelect = (proxy) => {
        setVisualProxy(proxy);
        setSelectedItem(null);
    };

    // Calculate slots based on selected item and quantity
    const calculateSlotsFromItem = () => {
        const itemQuantity = formData.items[0]?.quantity || 1;
        
        if (selectedItem) {
            const slotsNeeded = Math.ceil(itemQuantity * selectedItem.slot_value);
            return { slotsNeeded, reference: selectedItem.reference, itemsPerSlot: Math.round(1 / selectedItem.slot_value) };
        }
        
        if (visualProxy) {
            const slotsNeeded = Math.ceil(itemQuantity * visualProxy.slot_value);
            return { slotsNeeded, reference: `1 Slot holds ${visualProxy.items_per_slot} items of this size`, itemsPerSlot: visualProxy.items_per_slot };
        }
        
        return { slotsNeeded: formData.slots_needed, reference: null, itemsPerSlot: 2 };
    };

    // Fetch smart recommendations
    const fetchRecommendations = async (storageCategory, perishableType) => {
        setRecommendationsLoading(true);
        try {
            const response = await axios.post(`${API}/recommendations/storage`, {
                storage_category: storageCategory,
                perishable_type: perishableType,
                slots_needed: formData.slots_needed || 1,
                user_city: formData.pickup_location.city,
                user_state: formData.pickup_location.state
            });
            setRecommendations(response.data.recommendations || []);
        } catch (error) {
            console.error('Failed to fetch recommendations:', error);
            setRecommendations([]);
        } finally {
            setRecommendationsLoading(false);
        }
    };

    // Refresh recommendations when slots change
    useEffect(() => {
        if (formData.storage_category && formData.perishable_type && formData.order_type === 'storage') {
            const timer = setTimeout(() => {
                fetchRecommendations(formData.storage_category, formData.perishable_type);
            }, 500);
            return () => clearTimeout(timer);
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [formData.slots_needed, formData.pickup_location.city]);

    // Select a recommended asset
    const selectRecommendation = (recommendation) => {
        // Pre-fill the form with the recommendation
        toast.success(`Selected ${recommendation.name}`);
        
        // Add to matches and go to step 2
        setMatches([{
            asset_id: recommendation.id,
            name: recommendation.name,
            asset_type: recommendation.asset_type,
            location: recommendation.location,
            is_trusted: recommendation.is_trusted,
            available_slots: recommendation.available_slots,
            price_per_slot: recommendation.price_per_slot,
            estimated_price: recommendation.estimated_price,
            slot_reference: recommendation.slot_reference,
            match_score: recommendation.match_score,
            match_reasons: recommendation.match_reasons
        }]);
        setSelectedMatch(0);
        setStep(2);
    };

    const handleCategoryChange = (field, value) => {
        const newData = { ...formData, [field]: value };
        setFormData(newData);
        fetchSlotReference(
            field === 'storage_category' ? value : formData.storage_category,
            field === 'perishable_type' ? value : formData.perishable_type
        );
    };

    // Calculate dynamic output text based on slots
    const getSlotOutputText = () => {
        if (!slotReference || !formData.slots_needed) return '';
        const slots = formData.slots_needed;
        
        // Parse reference text to get multiplier
        if (slotReference.quadrant === 'Q1') {
            return `${slots} Slots = ~${slots * 2} Bags of Rice/Grains`;
        } else if (slotReference.quadrant === 'Q2') {
            return `${slots} Slots = ~${slots * 3} Plastic Crates of Produce`;
        } else if (slotReference.quadrant === 'Q3') {
            return `${slots} Slots = ~${slots} Large Cartons`;
        } else if (slotReference.quadrant === 'Q4') {
            return `${slots} Slots = ~${slots * 2} Medium Cartons`;
        }
        return '';
    };

    const requestMatches = async (excluded) => {
        const response = await axios.post(`${API}/orders/match`, {
            ...formData,
            exclude_driver_ids: excluded,
        });
        setMatches(response.data.matches || []);
        setMatchMeta({
            type: response.data.match_type,
            city: response.data.city || formData.pickup_location.city,
            target: response.data.target || 3,
        });
        return response.data;
    };

    const findMatches = async () => {
        if (!formData.pickup_location.city) {
            toast.error('Please enter pickup city');
            return;
        }
        if (formData.items.some(item => !item.name || !item.quantity)) {
            toast.error('Please fill in all item details');
            return;
        }

        setMatchLoading(true);
        setExcludedDrivers([]);
        setSelectedMatch(null);
        try {
            const data = await requestMatches([]);
            setStep(2);
            if (data.matches?.length === 0) {
                toast.info(data.match_type === 'driver_scored'
                    ? `No available drivers in ${data.city || formData.pickup_location.city} right now.`
                    : 'No matches found. Try adjusting your requirements.');
            }
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to find matches');
        } finally {
            setMatchLoading(false);
        }
    };

    // Merchant rejects a recommended driver -> next best in the city takes the slot
    const removeRecommendedDriver = async (rec) => {
        const next = [...excludedDrivers, rec.driverId];
        setRemovingDriverId(rec.driverId);
        try {
            setExcludedDrivers(next);
            const data = await requestMatches(next);
            const before = matches.length - 1;
            if ((data.matches?.length || 0) > before) {
                toast.success(`${rec.name} removed. Next best driver added.`);
            } else {
                toast.info(`${rec.name} removed. No other drivers available in ${data.city || 'this city'} right now.`);
            }
        } catch (error) {
            toast.error('Could not refresh recommendations');
        } finally {
            setRemovingDriverId(null);
        }
    };

    const refreshRecommendations = async () => {
        setMatchLoading(true);
        try {
            await requestMatches(excludedDrivers);
        } catch (error) {
            toast.error('Could not refresh recommendations');
        } finally {
            setMatchLoading(false);
        }
    };

    // Create the delivery order and offer it to the top 3 drivers at once
    const dispatchDeliveryOrder = async () => {
        setDispatching(true);
        try {
            const response = await axios.post(`${API}/orders/auto-dispatch`, {
                ...orderPayload(),
                exclude_driver_ids: excludedDrivers,
            });
            setCreatedOrder(response.data);
            setStep(4);
            response.data.dispatched_to > 0
                ? toast.success(response.data.message)
                : toast.info(response.data.message);
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to create order');
        } finally {
            setDispatching(false);
        }
    };

    const createOrder = async (withPayment = false) => {
        setLoading(true);
        try {
            const response = await axios.post(`${API}/orders`, orderPayload());
            const order = response.data;
            setCreatedOrder(order);
            
            if (withPayment && selectedMatch !== null && matches[selectedMatch]) {
                // Initialize Paystack payment
                setPaymentLoading(true);
                try {
                    const paymentResponse = await axios.post(`${API}/payments/initialize`, {
                        amount: matches[selectedMatch].estimated_price,
                        email: user?.email,
                        callback_url: `${window.location.origin}/payment/callback`,
                        order_id: order.id,
                        metadata: {
                            order_type: formData.order_type,
                            tracking_code: order.tracking_code
                        }
                    });
                    
                    // Redirect to Paystack
                    window.location.href = paymentResponse.data.authorization_url;
                } catch (paymentError) {
                    console.error('Payment error:', paymentError);
                    toast.error('Payment initialization failed. Order created without payment.');
                    navigate('/orders');
                } finally {
                    setPaymentLoading(false);
                }
            } else {
                toast.success(`Order created! Tracking: ${order.tracking_code}`);
                navigate('/orders');
            }
        } catch (error) {
            toast.error(error.response?.data?.detail || 'Failed to create order');
        } finally {
            setLoading(false);
        }
    };

    return (
        <DashboardLayout>
            <div className="max-w-4xl mx-auto space-y-6">
                {/* Header */}
                <div>
                    <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="new-order-title">
                        Create New Order
                    </h1>
                    <p className="text-muted-foreground mt-1">
                        Find the best logistics solution for your needs
                    </p>
                </div>

                {/* Progress Steps */}
                <div className="flex items-center gap-4">
                    {[
                        { n: 1, label: 'Details' },
                        { n: 2, label: isDeliveryFlow ? 'Drivers' : 'Match' },
                        { n: 3, label: 'Confirm' },
                        ...(isDeliveryFlow ? [{ n: 4, label: 'Dispatch' }] : []),
                    ].map((s, i) => (
                        <div key={s.n} className="contents">
                            {i > 0 && <div className="flex-1 h-px bg-border" />}
                            <div className={`flex items-center gap-2 ${step >= s.n ? 'text-foreground' : 'text-muted-foreground'}`}>
                                <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium transition-colors ${step >= s.n ? 'bg-primary text-primary-foreground' : 'bg-muted'}`}>
                                    {step > s.n ? <CheckCircle2 className="w-4 h-4" /> : s.n}
                                </div>
                                <span className="hidden sm:inline">{s.label}</span>
                            </div>
                        </div>
                    ))}
                </div>

                {/* Step 1: Order Details */}
                {step === 1 && (
                    <div className="space-y-6">
                        {/* Order Type */}
                        <Card className="rounded-sm">
                            <CardHeader>
                                <CardTitle className="text-lg">What do you need?</CardTitle>
                            </CardHeader>
                            <CardContent>
                                <RadioGroup
                                    value={formData.order_type}
                                    onValueChange={(value) => setFormData({ ...formData, order_type: value })}
                                    className="grid grid-cols-1 sm:grid-cols-3 gap-4"
                                >
                                    <Label 
                                        htmlFor="delivery" 
                                        className={`flex items-center gap-3 p-4 border rounded-sm cursor-pointer transition-colors ${formData.order_type === 'delivery' ? 'border-primary bg-primary/5' : 'hover:border-primary/50'}`}
                                    >
                                        <RadioGroupItem value="delivery" id="delivery" />
                                        <Truck className="w-5 h-5" />
                                        <div>
                                            <div className="font-medium">Delivery</div>
                                            <div className="text-xs text-muted-foreground">Transport goods</div>
                                        </div>
                                    </Label>
                                    <Label 
                                        htmlFor="storage" 
                                        className={`flex items-center gap-3 p-4 border rounded-sm cursor-pointer transition-colors ${formData.order_type === 'storage' ? 'border-primary bg-primary/5' : 'hover:border-primary/50'}`}
                                    >
                                        <RadioGroupItem value="storage" id="storage" />
                                        <Warehouse className="w-5 h-5" />
                                        <div>
                                            <div className="font-medium">Storage</div>
                                            <div className="text-xs text-muted-foreground">Store inventory</div>
                                        </div>
                                    </Label>
                                    <Label 
                                        htmlFor="bundled" 
                                        className={`flex items-center gap-3 p-4 border rounded-sm cursor-pointer transition-colors ${formData.order_type === 'bundled' ? 'border-primary bg-primary/5' : 'hover:border-primary/50'}`}
                                    >
                                        <RadioGroupItem value="bundled" id="bundled" />
                                        <Package className="w-5 h-5" />
                                        <div>
                                            <div className="font-medium">Bundled</div>
                                            <div className="text-xs text-muted-foreground">Transport + Storage</div>
                                        </div>
                                    </Label>
                                </RadioGroup>
                            </CardContent>
                        </Card>

                        {/* Items */}
                        <Card className="rounded-sm">
                            <CardHeader className="flex flex-row items-center justify-between">
                                <CardTitle className="text-lg">Items</CardTitle>
                                <Button variant="outline" size="sm" onClick={addItem} className="rounded-sm" data-testid="add-item-btn">
                                    <Plus className="w-4 h-4 mr-1" /> Add Item
                                </Button>
                            </CardHeader>
                            <CardContent className="space-y-4">
                                {formData.items.map((item, index) => (
                                    <div key={index} className="flex gap-3 items-end">
                                        <div className="flex-1 space-y-1">
                                            <Label>Item Name</Label>
                                            <Input
                                                placeholder="e.g., Fresh Fish, Maize"
                                                value={item.name}
                                                onChange={(e) => updateItem(index, 'name', e.target.value)}
                                                className="rounded-sm"
                                                data-testid={`item-name-${index}`}
                                            />
                                        </div>
                                        <div className="w-24 space-y-1">
                                            <Label>Qty</Label>
                                            <Input
                                                type="number"
                                                min="1"
                                                value={item.quantity}
                                                onChange={(e) => updateItem(index, 'quantity', parseInt(e.target.value) || 1)}
                                                className="rounded-sm"
                                            />
                                        </div>
                                        <div className="w-40 space-y-1">
                                            <Label>Unit</Label>
                                            <UnitComboSelect
                                                value={item.unit}
                                                onChange={(v) => updateItem(index, 'unit', v)}
                                            />
                                        </div>
                                        <div className="flex items-center gap-2 pb-0.5">
                                            <label className="flex items-center gap-1 text-xs cursor-pointer">
                                                <input
                                                    type="checkbox"
                                                    checked={item.requires_refrigeration}
                                                    onChange={(e) => updateItem(index, 'requires_refrigeration', e.target.checked)}
                                                    className="rounded"
                                                />
                                                Cold
                                            </label>
                                            {formData.items.length > 1 && (
                                                <Button 
                                                    variant="ghost" 
                                                    size="icon" 
                                                    className="h-8 w-8"
                                                    onClick={() => removeItem(index)}
                                                >
                                                    <Trash2 className="w-4 h-4 text-muted-foreground" />
                                                </Button>
                                            )}
                                        </div>
                                    </div>
                                ))}
                            </CardContent>
                        </Card>

                        {/* Locations */}
                        <Card className="rounded-sm">
                            <CardHeader>
                                <CardTitle className="text-lg">Locations</CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-6">
                                <div className="space-y-4">
                                    <Label className="text-base font-medium">Pickup Location</Label>
                                    <div className="grid grid-cols-2 gap-4">
                                        <div className="space-y-1">
                                            <Label>City *</Label>
                                            <Input
                                                placeholder="Lagos"
                                                value={formData.pickup_location.city}
                                                onChange={(e) => setFormData({
                                                    ...formData,
                                                    pickup_location: { ...formData.pickup_location, city: e.target.value }
                                                })}
                                                className="rounded-sm"
                                                data-testid="pickup-city"
                                            />
                                        </div>
                                        <div className="space-y-1">
                                            <Label>State</Label>
                                            <Input
                                                placeholder="Lagos"
                                                value={formData.pickup_location.state}
                                                onChange={(e) => setFormData({
                                                    ...formData,
                                                    pickup_location: { ...formData.pickup_location, state: e.target.value }
                                                })}
                                                className="rounded-sm"
                                            />
                                        </div>
                                    </div>
                                    <div className="space-y-1">
                                        <Label>Address</Label>
                                        <Input
                                            placeholder="Full address"
                                            value={formData.pickup_location.address}
                                            onChange={(e) => setFormData({
                                                ...formData,
                                                pickup_location: { ...formData.pickup_location, address: e.target.value }
                                            })}
                                            className="rounded-sm"
                                        />
                                    </div>
                                </div>

                                {(formData.order_type === 'delivery' || formData.order_type === 'bundled') && (
                                    <div className="space-y-4 pt-4 border-t">
                                        <Label className="text-base font-medium">Delivery Location</Label>
                                        <div className="grid grid-cols-2 gap-4">
                                            <div className="space-y-1">
                                                <Label>City</Label>
                                                <Input
                                                    placeholder="Kaduna"
                                                    value={formData.delivery_location.city}
                                                    onChange={(e) => setFormData({
                                                        ...formData,
                                                        delivery_location: { ...formData.delivery_location, city: e.target.value }
                                                    })}
                                                    className="rounded-sm"
                                                    data-testid="delivery-city"
                                                />
                                            </div>
                                            <div className="space-y-1">
                                                <Label>State</Label>
                                                <Input
                                                    placeholder="Kaduna"
                                                    value={formData.delivery_location.state}
                                                    onChange={(e) => setFormData({
                                                        ...formData,
                                                        delivery_location: { ...formData.delivery_location, state: e.target.value }
                                                    })}
                                                    className="rounded-sm"
                                                />
                                            </div>
                                        </div>
                                        <div className="space-y-1">
                                            <Label>Address</Label>
                                            <Input
                                                placeholder="Full address"
                                                value={formData.delivery_location.address}
                                                onChange={(e) => setFormData({
                                                    ...formData,
                                                    delivery_location: { ...formData.delivery_location, address: e.target.value }
                                                })}
                                                className="rounded-sm"
                                                data-testid="delivery-address"
                                            />
                                        </div>

                                        {/* Recipient — receives the 6-digit delivery code */}
                                        <div className="rounded-sm border border-dashed border-primary/30 bg-primary/5 p-4 space-y-3">
                                            <div>
                                                <Label className="text-sm font-medium">Recipient</Label>
                                                <p className="text-xs text-muted-foreground">
                                                    We send them a delivery code to give the driver at drop-off. Leave blank if you are receiving it yourself.
                                                </p>
                                            </div>
                                            <div className="grid sm:grid-cols-3 gap-3">
                                                <Input
                                                    placeholder="Full name"
                                                    value={formData.recipient_name}
                                                    onChange={(e) => setFormData({ ...formData, recipient_name: e.target.value })}
                                                    className="rounded-sm bg-background"
                                                    maxLength={255}
                                                    data-testid="recipient-name"
                                                />
                                                <Input
                                                    type="tel"
                                                    placeholder="Phone"
                                                    value={formData.recipient_phone}
                                                    onChange={(e) => setFormData({ ...formData, recipient_phone: e.target.value })}
                                                    className="rounded-sm bg-background"
                                                    maxLength={30}
                                                    data-testid="recipient-phone"
                                                />
                                                <Input
                                                    type="email"
                                                    placeholder="Email (for the code)"
                                                    value={formData.recipient_email}
                                                    onChange={(e) => setFormData({ ...formData, recipient_email: e.target.value })}
                                                    className="rounded-sm bg-background"
                                                    data-testid="recipient-email"
                                                />
                                            </div>
                                        </div>
                                    </div>
                                )}

                                {(formData.order_type === 'storage' || formData.order_type === 'bundled') && (
                                    <div className="space-y-6 pt-4 border-t">
                                        {/* 4-Quadrant Category Selection */}
                                        <div className="space-y-4">
                                            <Label className="text-base font-medium">What are you storing?</Label>
                                            
                                            {/* Storage Category */}
                                            <div className="space-y-2">
                                                <Label>Category</Label>
                                                <div className="grid grid-cols-2 gap-3">
                                                    <button
                                                        type="button"
                                                        onClick={() => handleCategoryChange('storage_category', 'agricultural')}
                                                        className={`p-4 border rounded-sm text-left transition-colors ${formData.storage_category === 'agricultural' ? 'border-[#0952b5] bg-[#0952b5]/5' : 'hover:border-[#0952b5]/50'}`}
                                                        data-testid="category-agricultural"
                                                    >
                                                        <div className="font-medium">Agricultural</div>
                                                        <div className="text-xs text-muted-foreground">Grains, produce, livestock feed</div>
                                                    </button>
                                                    <button
                                                        type="button"
                                                        onClick={() => handleCategoryChange('storage_category', 'non_agricultural')}
                                                        className={`p-4 border rounded-sm text-left transition-colors ${formData.storage_category === 'non_agricultural' ? 'border-[#0952b5] bg-[#0952b5]/5' : 'hover:border-[#0952b5]/50'}`}
                                                        data-testid="category-non-agricultural"
                                                    >
                                                        <div className="font-medium">Non-Agricultural</div>
                                                        <div className="text-xs text-muted-foreground">Electronics, goods, materials</div>
                                                    </button>
                                                </div>
                                            </div>
                                            
                                            {/* Perishable Type */}
                                            <div className="space-y-2">
                                                <Label>Type</Label>
                                                <div className="grid grid-cols-2 gap-3">
                                                    <button
                                                        type="button"
                                                        onClick={() => handleCategoryChange('perishable_type', 'perishable')}
                                                        className={`p-4 border rounded-sm text-left transition-colors ${formData.perishable_type === 'perishable' ? 'border-emerald-600 bg-emerald-600/5' : 'hover:border-emerald-600/50'}`}
                                                        data-testid="type-perishable"
                                                    >
                                                        <div className="font-medium">Perishable</div>
                                                        <div className="text-xs text-muted-foreground">Requires cold storage</div>
                                                    </button>
                                                    <button
                                                        type="button"
                                                        onClick={() => handleCategoryChange('perishable_type', 'non_perishable')}
                                                        className={`p-4 border rounded-sm text-left transition-colors ${formData.perishable_type === 'non_perishable' ? 'border-emerald-600 bg-emerald-600/5' : 'hover:border-emerald-600/50'}`}
                                                        data-testid="type-non-perishable"
                                                    >
                                                        <div className="font-medium">Non-Perishable</div>
                                                        <div className="text-xs text-muted-foreground">Standard storage</div>
                                                    </button>
                                                </div>
                                            </div>
                                        </div>
                                        
                                        {/* Slot Booking */}
                                        <div className="space-y-4">
                                            <Label className="text-base font-medium">Select What You&apos;re Storing</Label>
                                            
                                            {/* Item Matrix */}
                                            {matrixItems.length > 0 && (
                                                <div className="space-y-3">
                                                    <Label className="text-sm text-muted-foreground">Common Items ({slotReference?.quadrant})</Label>
                                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                                                        {matrixItems.map((item, index) => (
                                                            <button
                                                                key={index}
                                                                type="button"
                                                                onClick={() => handleItemSelect(item)}
                                                                className={`p-3 border rounded-sm text-left transition-all ${
                                                                    selectedItem?.name === item.name 
                                                                        ? 'border-[#0952b5] bg-[#0952b5]/5 ring-1 ring-[#0952b5]/20' 
                                                                        : 'hover:border-[#0952b5]/50'
                                                                }`}
                                                                data-testid={`item-${index}`}
                                                            >
                                                                <div className="flex justify-between items-start">
                                                                    <span className="font-medium text-sm">{item.name}</span>
                                                                    <Badge variant="outline" className="text-xs">
                                                                        {item.slot_value} slots
                                                                    </Badge>
                                                                </div>
                                                                <p className="text-xs text-muted-foreground mt-1">{item.reference}</p>
                                                            </button>
                                                        ))}
                                                    </div>
                                                </div>
                                            )}
                                            
                                            {/* Visual Proxy Fallback for unlisted items */}
                                            {slotReference && (
                                                <div className="space-y-3 pt-4 border-t">
                                                    <Label className="text-sm text-muted-foreground">
                                                        Not on the list? Compare to a 50kg rice bag:
                                                    </Label>
                                                    <div className="grid grid-cols-2 gap-2">
                                                        {VISUAL_PROXY_OPTIONS.map((proxy, index) => (
                                                            <button
                                                                key={index}
                                                                type="button"
                                                                onClick={() => handleVisualProxySelect(proxy)}
                                                                className={`p-3 border rounded-sm text-left transition-all ${
                                                                    visualProxy?.label === proxy.label 
                                                                        ? 'border-emerald-600 bg-emerald-50' 
                                                                        : 'hover:border-emerald-600/50'
                                                                }`}
                                                                data-testid={`proxy-${index}`}
                                                            >
                                                                <div className="text-sm font-medium">{proxy.label}</div>
                                                                <div className="text-xs text-muted-foreground mt-1">
                                                                    1 Slot holds {proxy.items_per_slot} items
                                                                </div>
                                                            </button>
                                                        ))}
                                                    </div>
                                                </div>
                                            )}
                                            
                                            {/* Quantity and Duration */}
                                            <div className="flex items-end gap-4 pt-4">
                                                <div className="space-y-1">
                                                    <Label>Quantity (units)</Label>
                                                    <Input
                                                        type="number"
                                                        min="1"
                                                        value={formData.items[0]?.quantity || 1}
                                                        onChange={(e) => {
                                                            const newItems = [...formData.items];
                                                            newItems[0] = { ...newItems[0], quantity: parseInt(e.target.value) || 1 };
                                                            setFormData({ ...formData, items: newItems });
                                                        }}
                                                        className="rounded-sm w-32"
                                                        data-testid="quantity-input"
                                                    />
                                                </div>
                                                <div className="space-y-1">
                                                    <Label>Duration (days)</Label>
                                                    <Input
                                                        type="number"
                                                        min="1"
                                                        value={formData.storage_duration_days}
                                                        onChange={(e) => setFormData({
                                                            ...formData,
                                                            storage_duration_days: parseInt(e.target.value) || 1
                                                        })}
                                                        className="rounded-sm w-32"
                                                    />
                                                </div>
                                            </div>
                                            
                                            {/* Calculated Slots Output */}
                                            {(selectedItem || visualProxy) && (
                                                <div className="p-4 bg-emerald-50 rounded-sm border border-emerald-200">
                                                    <div className="flex justify-between items-center mb-2">
                                                        <span className="font-medium text-emerald-800">Slots Calculation</span>
                                                        <Badge className="bg-emerald-600">
                                                            {calculateSlotsFromItem().slotsNeeded} Slots Needed
                                                        </Badge>
                                                    </div>
                                                    <p className="text-sm text-emerald-700">
                                                        {formData.items[0]?.quantity || 1} × {selectedItem?.name || 'items'} 
                                                        {selectedItem ? ` (${selectedItem.slot_value} slots each)` : visualProxy ? ` (${visualProxy.slot_value} slots each)` : ''} 
                                                        = <span className="font-bold">{calculateSlotsFromItem().slotsNeeded} slots</span>
                                                    </p>
                                                    <p className="text-xs text-emerald-600 mt-1">
                                                        {calculateSlotsFromItem().reference}
                                                    </p>
                                                </div>
                                            )}
                                            
                                            {/* Smart Recommendations */}
                                            {slotReference && (
                                                <div className="mt-6 space-y-4">
                                                    <div className="flex items-center gap-2">
                                                        <Sparkles className="w-5 h-5 text-[#0952b5]" />
                                                        <Label className="text-base font-medium">Smart Recommendations</Label>
                                                        {recommendationsLoading && <Loader2 className="w-4 h-4 animate-spin text-[#0952b5]" />}
                                                    </div>
                                                    
                                                    {recommendations.length > 0 ? (
                                                        <div className="space-y-3">
                                                            {recommendations.map((rec, index) => (
                                                                <div 
                                                                    key={rec.id}
                                                                    className={`p-4 border rounded-sm cursor-pointer transition-all hover:border-[#0952b5] hover:shadow-md ${index === 0 ? 'border-[#0952b5] bg-[#0952b5]/5 ring-1 ring-[#0952b5]/20' : ''}`}
                                                                    onClick={() => selectRecommendation(rec)}
                                                                    data-testid={`recommendation-${index}`}
                                                                >
                                                                    <div className="flex items-start justify-between mb-2">
                                                                        <div className="flex items-center gap-2">
                                                                            <Warehouse className="w-5 h-5 text-[#0952b5]" />
                                                                            <div>
                                                                                <span className="font-medium">{rec.name}</span>
                                                                                {index === 0 && (
                                                                                    <Badge className="ml-2 bg-[#0952b5] text-white">Best Match</Badge>
                                                                                )}
                                                                                {rec.is_trusted && (
                                                                                    <Badge variant="outline" className="ml-2 border-emerald-500 text-emerald-600">
                                                                                        <Shield className="w-3 h-3 mr-1" />
                                                                                        Trusted
                                                                                    </Badge>
                                                                                )}
                                                                            </div>
                                                                        </div>
                                                                        <div className="text-right">
                                                                            <div className="text-lg font-bold text-[#0952b5]">
                                                                                {formatNaira(rec.estimated_price)}
                                                                            </div>
                                                                            <div className="text-xs text-muted-foreground">
                                                                                {formatNaira(rec.price_per_slot)}/slot
                                                                            </div>
                                                                        </div>
                                                                    </div>
                                                                    
                                                                    <div className="flex items-center gap-4 text-sm text-muted-foreground mb-2">
                                                                        <span className="flex items-center gap-1">
                                                                            <MapPin className="w-4 h-4" />
                                                                            {rec.location.city}, {rec.location.state}
                                                                        </span>
                                                                        <span className="flex items-center gap-1">
                                                                            <Star className="w-4 h-4 text-yellow-500" />
                                                                            {rec.owner_rating?.toFixed(1) || '0.0'}
                                                                        </span>
                                                                        <Badge variant="secondary" className="text-xs">
                                                                            {rec.proximity}
                                                                        </Badge>
                                                                    </div>
                                                                    
                                                                    <div className="flex flex-wrap gap-1">
                                                                        {rec.match_reasons?.map((reason, i) => (
                                                                            <Badge key={i} variant="outline" className="text-xs bg-emerald-50 text-emerald-700 border-emerald-200">
                                                                                <CheckCircle2 className="w-3 h-3 mr-1" />
                                                                                {reason}
                                                                            </Badge>
                                                                        ))}
                                                                    </div>
                                                                    
                                                                    <div className="mt-2 flex items-center justify-between text-xs">
                                                                        <span className="text-muted-foreground">
                                                                            {rec.available_slots} slots available
                                                                        </span>
                                                                        <span className="text-[#0952b5] font-medium">
                                                                            Match Score: {rec.match_score}%
                                                                        </span>
                                                                    </div>
                                                                </div>
                                                            ))}
                                                        </div>
                                                    ) : !recommendationsLoading ? (
                                                        <div className="p-4 text-center text-muted-foreground bg-muted/50 rounded-sm">
                                                            <Warehouse className="w-8 h-8 mx-auto mb-2 opacity-50" />
                                                            <p className="text-sm">No storage facilities match your criteria yet.</p>
                                                            <p className="text-xs">Try adjusting your location or category.</p>
                                                        </div>
                                                    ) : null}
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                )}
                            </CardContent>
                        </Card>

                        {/* Notes */}
                        <Card className="rounded-sm">
                            <CardHeader>
                                <CardTitle className="text-lg">Additional Notes</CardTitle>
                            </CardHeader>
                            <CardContent>
                                <Textarea
                                    placeholder="Any special requirements or instructions..."
                                    value={formData.notes}
                                    onChange={(e) => setFormData({ ...formData, notes: e.target.value })}
                                    className="rounded-sm"
                                />
                            </CardContent>
                        </Card>

                        <Button 
                            onClick={findMatches} 
                            className="w-full rounded-sm h-12"
                            disabled={matchLoading}
                            data-testid="find-matches-btn"
                        >
                            {matchLoading ? (
                                <Loader2 className="w-5 h-5 animate-spin" />
                            ) : (
                                <>
                                    <Zap className="w-5 h-5 mr-2" />
                                    Find Best Matches
                                </>
                            )}
                        </Button>
                    </div>
                )}

                {/* Step 2: Delivery — top 3 drivers in the pickup city */}
                {step === 2 && isDeliveryFlow && (
                    <div className="space-y-6">
                        <div className="flex items-start justify-between gap-4">
                            <div>
                                <h2 className="font-heading font-bold text-xl">Top drivers in {matchMeta.city}</h2>
                                <p className="text-sm text-muted-foreground mt-1">
                                    Ranked by distance, rating, trust tier and reliability. All {matches.length || matchMeta.target} will be offered the job; the first to accept gets it.
                                    Remove anyone you don't want and the next best driver takes their place.
                                </p>
                            </div>
                            <Button variant="outline" onClick={() => setStep(1)} className="rounded-sm shrink-0">
                                Back to Details
                            </Button>
                        </div>

                        {matches.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="py-12 text-center">
                                    <Truck className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                                    <h3 className="font-heading font-bold text-lg mb-2">No available drivers in {matchMeta.city}</h3>
                                    <p className="text-muted-foreground mb-4 max-w-md mx-auto">
                                        {excludedDrivers.length > 0
                                            ? `You've removed ${excludedDrivers.length} driver(s). No one else is available in this city right now.`
                                            : 'Drivers appear here when they go available in this city. Try again in a few minutes.'}
                                    </p>
                                    <div className="flex justify-center gap-3">
                                        {excludedDrivers.length > 0 && (
                                            <Button variant="ghost" className="rounded-sm" onClick={async () => {
                                                setExcludedDrivers([]);
                                                setMatchLoading(true);
                                                try { await requestMatches([]); } finally { setMatchLoading(false); }
                                            }}>
                                                Reset removed drivers
                                            </Button>
                                        )}
                                        <Button variant="outline" onClick={refreshRecommendations} className="rounded-sm" disabled={matchLoading}>
                                            {matchLoading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : null}
                                            Search again
                                        </Button>
                                    </div>
                                </CardContent>
                            </Card>
                        ) : (
                            <DriverRecommendationList
                                matches={matches}
                                target={matchMeta.target}
                                city={matchMeta.city}
                                onRemove={removeRecommendedDriver}
                                removingId={removingDriverId}
                                onSearchAgain={refreshRecommendations}
                                searching={matchLoading}
                            />
                        )}

                        {matches.length > 0 && (
                            <Button
                                onClick={() => setStep(3)}
                                className="w-full rounded-sm h-12"
                                data-testid="continue-to-confirm-btn"
                            >
                                Continue with {matches.length} driver{matches.length > 1 ? 's' : ''}
                                <ArrowRight className="w-5 h-5 ml-2" />
                            </Button>
                        )}
                    </div>
                )}

                {/* Step 2: Matches (storage / bundled) */}
                {step === 2 && !isDeliveryFlow && (
                    <div className="space-y-6">
                        <div className="flex items-center justify-between">
                            <h2 className="font-heading font-bold text-xl">Available Matches</h2>
                            <Button variant="outline" onClick={() => setStep(1)} className="rounded-sm">
                                Back to Details
                            </Button>
                        </div>

                        {matches.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="py-12 text-center">
                                    <Package className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                                    <h3 className="font-heading font-bold text-lg mb-2">No Matches Found</h3>
                                    <p className="text-muted-foreground mb-4">
                                        Try adjusting your requirements or locations.
                                    </p>
                                    <Button variant="outline" onClick={() => setStep(1)} className="rounded-sm">
                                        Edit Order
                                    </Button>
                                </CardContent>
                            </Card>
                        ) : (
                            <div className="space-y-4">
                                {matches.map((match, index) => (
                                    <Card 
                                        key={index} 
                                        className={`rounded-sm cursor-pointer transition-all ${selectedMatch === index ? 'border-primary ring-2 ring-primary/20' : 'hover:border-primary/50'}`}
                                        onClick={() => setSelectedMatch(index)}
                                        data-testid={`match-card-${index}`}
                                    >
                                        <CardContent className="p-6">
                                            <div className="flex items-start justify-between">
                                                <div className="space-y-3">
                                                    {match.type === 'bundled' ? (
                                                        <>
                                                            <div className="flex items-center gap-2">
                                                                <Badge className="bg-purple-100 text-purple-700">Bundled</Badge>
                                                                {match.is_trusted && (
                                                                    <Badge className="badge-gold">
                                                                        <Shield className="w-3 h-3 mr-1" />
                                                                        Trusted
                                                                    </Badge>
                                                                )}
                                                            </div>
                                                            <div className="flex items-center gap-4">
                                                                <div className="flex items-center gap-2">
                                                                    <Truck className="w-4 h-4 text-muted-foreground" />
                                                                    <span>{match.bundle?.vehicle?.name}</span>
                                                                </div>
                                                                <ArrowRight className="w-4 h-4 text-muted-foreground" />
                                                                <div className="flex items-center gap-2">
                                                                    <Warehouse className="w-4 h-4 text-muted-foreground" />
                                                                    <span>{match.bundle?.storage?.name}</span>
                                                                </div>
                                                            </div>
                                                            {match.savings > 0 && (
                                                                <div className="text-sm text-emerald-600 font-medium">
                                                                    Save {formatNaira(match.savings)} with bundle!
                                                                </div>
                                                            )}
                                                        </>
                                                    ) : (
                                                        <>
                                                            <div className="flex items-center gap-2">
                                                                <Badge variant="outline">{match.type}</Badge>
                                                                {match.is_trusted && (
                                                                    <Badge className="badge-gold">
                                                                        <Shield className="w-3 h-3 mr-1" />
                                                                        Trusted
                                                                    </Badge>
                                                                )}
                                                            </div>
                                                            <div className="font-medium">{match.asset?.name}</div>
                                                            <div className="text-sm text-muted-foreground">
                                                                {match.asset?.location?.city}, {match.asset?.location?.state}
                                                            </div>
                                                        </>
                                                    )}
                                                </div>
                                                <div className="text-right">
                                                    <div className="font-heading font-bold text-2xl">
                                                        {formatNaira(match.estimated_price)}
                                                    </div>
                                                    <div className="text-sm text-muted-foreground">estimated</div>
                                                    {selectedMatch === index && (
                                                        <CheckCircle2 className="w-6 h-6 text-primary mt-2 ml-auto" />
                                                    )}
                                                </div>
                                            </div>
                                        </CardContent>
                                    </Card>
                                ))}
                            </div>
                        )}

                        {matches.length > 0 && (
                            <Button 
                                onClick={() => setStep(3)} 
                                className="w-full rounded-sm h-12"
                                disabled={selectedMatch === null}
                                data-testid="continue-to-confirm-btn"
                            >
                                Continue to Confirm
                                <ArrowRight className="w-5 h-5 ml-2" />
                            </Button>
                        )}
                    </div>
                )}

                {/* Step 3: Confirm */}
                {step === 3 && (
                    <div className="space-y-6">
                        <div className="flex items-center justify-between">
                            <h2 className="font-heading font-bold text-xl">Confirm Order</h2>
                            <Button variant="outline" onClick={() => setStep(2)} className="rounded-sm">
                                Back to Matches
                            </Button>
                        </div>

                        {/* Payment Options */}
                        <Card className="rounded-sm border-primary/20">
                            <CardHeader className="pb-3">
                                <CardTitle className="text-base flex items-center gap-2">
                                    <CreditCard className="w-5 h-5 text-primary" />
                                    Payment Options
                                </CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-5">
                                {/* Payment Method */}
                                <div className="space-y-3">
                                    <Label className="text-sm font-medium">How will delivery be paid?</Label>
                                    <RadioGroup
                                        value={formData.payment_method}
                                        onValueChange={(val) => setFormData({ ...formData, payment_method: val })}
                                        className="grid grid-cols-3 gap-3"
                                    >
                                        {[
                                            { value: 'transfer', label: 'Bank Transfer', desc: 'Via DVA' },
                                            { value: 'cash', label: 'Cash', desc: 'Pay driver' },
                                            { value: 'online', label: 'Online', desc: 'Paystack' },
                                        ].map(opt => (
                                            <label
                                                key={opt.value}
                                                className={`flex flex-col items-center gap-1 p-3 rounded-lg border-2 cursor-pointer transition-all text-center
                                                    ${formData.payment_method === opt.value
                                                        ? 'border-primary bg-primary/5'
                                                        : 'border-border hover:border-primary/30'
                                                    }`}
                                            >
                                                <RadioGroupItem value={opt.value} className="sr-only" />
                                                <span className="font-medium text-sm">{opt.label}</span>
                                                <span className="text-xs text-muted-foreground">{opt.desc}</span>
                                            </label>
                                        ))}
                                    </RadioGroup>
                                </div>

                                {/* Payment Bearer */}
                                <div className="space-y-3">
                                    <Label className="text-sm font-medium">Who pays for delivery?</Label>
                                    <RadioGroup
                                        value={formData.payment_bearer}
                                        onValueChange={(val) => setFormData({ ...formData, payment_bearer: val })}
                                        className="grid grid-cols-2 gap-3"
                                    >
                                        {[
                                            { value: 'sender', label: 'I will pay', desc: 'Sender pays delivery fee' },
                                            { value: 'recipient', label: 'Recipient pays', desc: 'Pay on delivery' },
                                        ].map(opt => (
                                            <label
                                                key={opt.value}
                                                className={`flex flex-col items-center gap-1 p-3 rounded-lg border-2 cursor-pointer transition-all text-center
                                                    ${formData.payment_bearer === opt.value
                                                        ? 'border-primary bg-primary/5'
                                                        : 'border-border hover:border-primary/30'
                                                    }`}
                                            >
                                                <RadioGroupItem value={opt.value} className="sr-only" />
                                                <span className="font-medium text-sm">{opt.label}</span>
                                                <span className="text-xs text-muted-foreground">{opt.desc}</span>
                                            </label>
                                        ))}
                                    </RadioGroup>
                                </div>
                            </CardContent>
                        </Card>

                        <Card className="rounded-sm">
                            <CardHeader>
                                <CardTitle>Order Summary</CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-4">
                                <div className="flex justify-between py-2 border-b">
                                    <span className="text-muted-foreground">Order Type</span>
                                    <span className="font-medium capitalize">{formData.order_type}</span>
                                </div>
                                <div className="flex justify-between py-2 border-b">
                                    <span className="text-muted-foreground">Items</span>
                                    <span className="font-medium">
                                        {formData.items.map(i => `${i.quantity} ${i.unit} ${i.name}`).join(', ')}
                                    </span>
                                </div>
                                <div className="flex justify-between py-2 border-b">
                                    <span className="text-muted-foreground">Pickup</span>
                                    <span className="font-medium">{formData.pickup_location.city}</span>
                                </div>
                                {formData.delivery_location.city && (
                                    <div className="flex justify-between py-2 border-b">
                                        <span className="text-muted-foreground">Delivery</span>
                                        <span className="font-medium">{formData.delivery_location.city}</span>
                                    </div>
                                )}
                                {isDeliveryFlow && (
                                    <div className="flex justify-between py-2 border-b">
                                        <span className="text-muted-foreground">Drivers to notify</span>
                                        <span className="font-medium text-right">
                                            {matches.map(m => m.full_name?.split(' ')[0]).filter(Boolean).join(', ')}
                                            <span className="block text-xs text-muted-foreground font-normal">Top {matches.length} in {matchMeta.city} · first to accept wins</span>
                                        </span>
                                    </div>
                                )}
                                {selectedMatch !== null && matches[selectedMatch] && (
                                    <div className="flex justify-between py-2 pt-4 border-t">
                                        <span className="font-medium">Estimated Total</span>
                                        <span className="font-heading font-bold text-xl">
                                            {formatNaira(matches[selectedMatch].estimated_price)}
                                        </span>
                                    </div>
                                )}
                            </CardContent>
                        </Card>

                        {isDeliveryFlow ? (
                            <Button
                                onClick={dispatchDeliveryOrder}
                                className="w-full rounded-sm h-12 bg-emerald-600 hover:bg-emerald-700"
                                disabled={dispatching}
                                data-testid="dispatch-order-btn"
                            >
                                {dispatching ? (
                                    <Loader2 className="w-5 h-5 animate-spin" />
                                ) : (
                                    <>
                                        <Zap className="w-5 h-5 mr-2" />
                                        Confirm & notify {matches.length} driver{matches.length > 1 ? 's' : ''}
                                    </>
                                )}
                            </Button>
                        ) : (
                        <div className="flex flex-col sm:flex-row gap-4">
                            <Button 
                                onClick={() => createOrder(true)} 
                                className="flex-1 rounded-sm h-12 bg-emerald-600 hover:bg-emerald-700"
                                disabled={loading || paymentLoading}
                                data-testid="pay-now-btn"
                            >
                                {paymentLoading ? (
                                    <Loader2 className="w-5 h-5 animate-spin" />
                                ) : (
                                    <>
                                        <CreditCard className="w-5 h-5 mr-2" />
                                        Pay Now with Paystack
                                    </>
                                )}
                            </Button>
                            <Button 
                                onClick={() => createOrder(false)} 
                                variant="outline"
                                className="flex-1 rounded-sm h-12"
                                disabled={loading || paymentLoading}
                                data-testid="confirm-order-btn"
                            >
                                {loading ? (
                                    <Loader2 className="w-5 h-5 animate-spin" />
                                ) : (
                                    <>
                                        <CheckCircle2 className="w-5 h-5 mr-2" />
                                        Pay Later
                                    </>
                                )}
                            </Button>
                        </div>
                        )}
                    </div>
                )}

                {/* Step 4: Live driver offers (delivery) */}
                {step === 4 && createdOrder && (
                    <div className="space-y-6">
                        <div className="flex items-start justify-between gap-4">
                            <div>
                                <h2 className="font-heading font-bold text-xl">Finding your driver</h2>
                                <p className="text-sm text-muted-foreground mt-1">
                                    Order <code className="bg-muted px-1.5 py-0.5 rounded">{createdOrder.tracking_code}</code> ·
                                    {' '}if a driver declines or you remove one, the next best driver in the city is offered automatically.
                                </p>
                            </div>
                            <Button variant="outline" onClick={() => navigate('/orders')} className="rounded-sm shrink-0">
                                View orders
                            </Button>
                        </div>
                        <DriverOffersPanel orderId={createdOrder.id} />
                    </div>
                )}
            </div>
        </DashboardLayout>
    );
}
