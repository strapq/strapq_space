import { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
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
    Sparkles,
    Building2,
    DollarSign,
    Calculator,
    LocateFixed,
    Bike,
    Calendar,
    Users,
} from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { DriverRecommendationList, DriverOffersPanel } from '@/components/orders/DriverRecommendations';
import { Switch } from '@/components/ui/switch';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { useFeatures } from '@/hooks/usePublicConfig';
import { apiError } from '@/lib/apiError';
import { NIGERIAN_STATES } from '@/lib/nigeria';
import { VehicleTypePicker } from '@/components/VehicleTypePicker';
import { ItemPhotoInput } from '@/components/orders/ItemPhotoInput';
import { WhatsAppShareButton } from '@/components/orders/WhatsAppShareButton';
import { RecipientSection } from '@/components/orders/RecipientSection';
import { ItemsBuilder } from '@/components/orders/ItemsBuilder';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// ── Unit Groups for Item Quantity ─────────────────────────────────────────
const UNIT_GROUPS = [
    { group: 'Weight', units: ['kg', 'metric tonne (MT)', 'g', 'lb'] },
    { group: 'Volume', units: ['litre', 'gallon', 'cubic metre (m³)', 'fluid ounce (fl oz)', 'millilitre (ml)'] },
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
                <svg className="w-3 h-3 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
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

// 0.1 → "100 m", 5 → "5 km"
const formatRadius = (km) => (km < 1 ? `${Math.round(km * 1000)} m` : `${km % 1 === 0 ? km : km.toFixed(1)} km`);

export default function NewOrderPage() {
    const navigate = useNavigate();
    const [searchParams] = useSearchParams();
    const initialDriver = searchParams.get('driver');   // from My Drivers → "Send request"
    const { user } = useAuth();
    const features = useFeatures();
    // Businesses must be verified before sending (individuals don't need to be)
    const needsVerification = user?.active_role === 'merchant' && user?.verification_status !== 'verified';
    const handleOrderError = (error, fallback) => {
        const detail = error?.response?.data?.detail;
        if (detail?.code === 'verification_required') {
            toast.error(detail.message);
            navigate('/verification');
            return;
        }
        toast.error(apiError(error, fallback));
    };          // launch-phase flags (providers / storage are Phase 2)
    const [locating, setLocating] = useState(false);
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
    const [keepSearching, setKeepSearching] = useState(true); // order.auto_dispatch
    const isDeliveryFlow = matchMeta?.type === 'driver_scored';

    const [logisticsPartners, setLogisticsPartners] = useState([]);
    const [partnersLoading, setPartnersLoading] = useState(false);
    const [calculatedFee, setCalculatedFee] = useState(2500);
    const [selectedPartnerDetails, setSelectedPartnerDetails] = useState(null);
    const [savedDrivers, setSavedDrivers] = useState([]);   // "My Drivers"
    const [wideSearchPrompt, setWideSearchPrompt] = useState(false); // nobody within 500 m
    const [sendDialogOpen, setSendDialogOpen] = useState(false);     // who gets it + how you pay
    const [itemDraft, setItemDraft] = useState('');                   // typed but not added yet
    const [recipientContact, setRecipientContact] = useState('phone'); // phone | email (one, not both)

    const [formData, setFormData] = useState({
        order_type: 'delivery',
        items: [],                   // built in ItemsBuilder ("200 bags of 50kg Tomato Jos Rice")
        // lat/lng stay null unless pinned via "Use my location"; the server geocodes the address
        pickup_location: { address: '', landmark: '', city: '', state: '', country: 'Nigeria', lat: null, lng: null },
        delivery_location: { address: '', landmark: '', city: '', state: '', country: 'Nigeria', lat: null, lng: null },
        storage_duration_days: 1,
        slots_needed: 1,
        storage_category: '',  // agricultural / non_agricultural
        perishable_type: '',   // perishable / non_perishable
        notes: '',
        is_instant: true,            // "When do you need to send?" Now = true, Later = false (Delivery Requests)
        preferred_date: '',          // Later: date window start (YYYY-MM-DD)
        date_window_end: '',         // Later: optional end
        delivery_audience: initialDriver ? 'my_drivers' : 'general', // general | my_drivers | both
        target_driver_ids: initialDriver ? [initialDriver] : [],
        payment_method: 'transfer',  // cash | transfer | online
        payment_bearer: 'sender',    // sender | recipient
        recipient_name: '',          // who receives the goods (gets the delivery code)
        recipient_phone: '',
        recipient_email: '',
        recipient_is_sender: false,  // "I'm receiving it myself"
        pricing_mode: 'name_price',  // 'name_price' | 'logistics_company'
        offered_price: 2500,
        logistics_partner_id: '',
        vehicle_types: [],           // [] = any vehicle; several = any of them
    });

    // The sender's saved drivers ("My Drivers") for targeted requests
    useEffect(() => {
        axios.get(`${API}/my-drivers`).then((res) => setSavedDrivers(res.data?.drivers || [])).catch(() => { });
    }, []);

    // Load available logistics partners on mount
    useEffect(() => {
        let isMounted = true;
        if (!features.providers) return () => { isMounted = false; };
        const loadPartners = async () => {
            setPartnersLoading(true);
            try {
                const res = await axios.get(`${API}/logistics-partners`);
                if (isMounted) {
                    setLogisticsPartners(res.data || []);
                }
            } catch (err) {
                console.error('Failed to load logistics partners:', err);
            } finally {
                if (isMounted) setPartnersLoading(false);
            }
        };
        loadPartners();
        return () => { isMounted = false; };
    }, [features.providers]);

    // Estimate straight-line distance in km between pickup & delivery coordinates
    const calculateEstimatedDistance = () => {
        const p = formData.pickup_location;
        const d = formData.delivery_location;
        if (p?.lat && p?.lng && d?.lat && d?.lng) {
            const R = 6371;
            const dLat = (d.lat - p.lat) * Math.PI / 180;
            const dLng = (d.lng - p.lng) * Math.PI / 180;
            const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
                Math.cos(p.lat * Math.PI / 180) * Math.cos(d.lat * Math.PI / 180) *
                Math.sin(dLng / 2) * Math.sin(dLng / 2);
            const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
            return Math.max(1, Math.round(R * c));
        }
        return 10;
    };

    // Compute delivery fee for a specific logistics partner
    const computePartnerCost = (partner) => {
        if (!partner) return 2500;
        const dist = calculateEstimatedDistance();
        if (partner.pricing_model === 'static') {
            const routeKey = `${formData.pickup_location.city}->${formData.delivery_location.city}`;
            return (partner.static_rates && partner.static_rates[routeKey]) || 2000;
        }
        const base = partner.base_drop_fee || 1000;
        const perKm = partner.price_per_km || 100;
        return Math.round(base + (perKm * dist));
    };

    const handleSelectPartner = (partner) => {
        const cost = computePartnerCost(partner);
        setFormData(prev => ({
            ...prev,
            logistics_partner_id: partner.id,
            offered_price: cost
        }));
        setSelectedPartnerDetails(partner);
        setCalculatedFee(cost);
    };

    const handlePriceChange = (val) => {
        const num = Math.max(0, parseInt(val) || 0);
        setFormData(prev => ({
            ...prev,
            offered_price: num
        }));
        setCalculatedFee(num);
    };

    // Combine street address + optional landmark so drivers always see it on web & mobile
    const formatLocation = (loc) => {
        const addr = (loc.address || '').trim();
        const lm = (loc.landmark || '').trim();
        const combined = addr && lm ? `${addr} (Landmark: ${lm})` : (addr || (lm ? `Near ${lm}` : ''));
        return {
            ...loc,
            address: combined,
            landmark: lm || null,
            city: (loc.city || '').trim(),
            state: loc.state || '',
            country: 'Nigeria',
        };
    };

    // Blank recipient fields → null (the API validates email format)
    const orderPayload = () => ({
        ...formData,
        pickup_location: formatLocation(formData.pickup_location),
        delivery_location: formatLocation(formData.delivery_location),
        recipient_is_sender: !!formData.recipient_is_sender,
        recipient_name: formData.recipient_is_sender ? null : ((formData.recipient_name || '').trim() || null),
        recipient_phone: formData.recipient_is_sender || recipientContact !== 'phone' ? null : ((formData.recipient_phone || '').trim() || null),
        recipient_email: formData.recipient_is_sender || recipientContact !== 'email' ? null : ((formData.recipient_email || '').trim() || null),
        offered_price: calculatedFee,
        delivery_fee: calculatedFee,
        total_price: calculatedFee,
        vehicle_type: formData.vehicle_types[0] || null,
        vehicle_types: formData.vehicle_types.length ? formData.vehicle_types : null,
        // Logistics-company pricing is launch Phase 2
        pricing_mode: features.providers ? formData.pricing_mode : 'name_price',
        logistics_partner_id: (features.providers && formData.logistics_partner_id) || null,
    });

    // Pin the pickup to the browser's GPS (more precise than the typed address)
    const useMyLocation = () => {
        if (!navigator.geolocation) { toast.error('Location is not available in this browser'); return; }
        setLocating(true);
        navigator.geolocation.getCurrentPosition(
            (pos) => {
                setFormData(prev => ({
                    ...prev,
                    pickup_location: { ...prev.pickup_location, lat: pos.coords.latitude, lng: pos.coords.longitude },
                }));
                setLocating(false);
                toast.success('Pickup pinned to your current location');
            },
            () => { setLocating(false); toast.error('Could not get your location. Type the address instead.'); },
            { enableHighAccuracy: true, timeout: 10000 }
        );
    };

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

    const requestMatches = async (excluded, maxRadiusKm = null) => {
        const response = await axios.post(`${API}/orders/match`, {
            ...orderPayload(),
            exclude_driver_ids: excluded,
            ...(maxRadiusKm ? { max_radius_km: maxRadiusKm } : {}),
        });
        setMatches(response.data.matches || []);
        if (response.data.estimated_delivery_fee) {
            setCalculatedFee(response.data.estimated_delivery_fee);
        }
        setMatchMeta({
            type: response.data.match_type,
            city: response.data.city || formData.pickup_location.city,
            target: response.data.target || 3,
            deliveryFee: response.data.estimated_delivery_fee || calculatedFee,
            partnerName: response.data.partner_name,
            radiusKm: response.data.search_radius_km,
            maxRadiusKm: response.data.max_radius_km,
        });
        return response.data;
    };

    // Everything on the form except "who gets it" (asked in the pop-up)
    const validateDetails = () => {
        const pick = formData.pickup_location;
        const drop = formData.delivery_location;
        if (!pick.city && !pick.address && pick.lat == null) {
            toast.error('Enter the pickup address and city (or use your location)');
            return;
        }
        if (formData.order_type !== 'storage' && !drop.city && !drop.address) {
            toast.error('Enter the delivery address and city');
            return;
        }
        if (formData.order_type !== 'storage' && !formData.recipient_is_sender) {
            const phone = (formData.recipient_phone || '').trim();
            const email = (formData.recipient_email || '').trim();
            if (recipientContact === 'phone' && phone.replace(/\D/g, '').length < 10) {
                toast.error("Add the recipient's phone number (or switch to email), or choose \"I'm receiving it\"");
                return;
            }
            if (recipientContact === 'email' && !/^\S+@\S+\.\S+$/.test(email)) {
                toast.error("Add the recipient's email (or switch to phone), or choose \"I'm receiving it\"");
                return;
            }
        }
        if (itemDraft) {
            toast.error(`Tap "Add to list" to include "${itemDraft}" — or clear it`);
            return;
        }
        if (!formData.items.length || formData.items.some(item => !item.name || !item.quantity)) {
            toast.error('Add at least one item to your list');
            return;
        }
        return true;
    };

    // "Make delivery" / "Post delivery": check the form, then ask who gets it + how you'll pay
    const openSendDialog = () => {
        if (!validateDetails()) return;
        if (formData.order_type === 'delivery' && formData.pricing_mode !== 'logistics_company') {
            setSendDialogOpen(true);
        } else {
            findMatches();
        }
    };

    const findMatches = async () => {
        if (!validateDetails()) return;
        if (formData.order_type === 'delivery' && formData.delivery_audience !== 'general'
            && !(formData.target_driver_ids || []).length) {
            toast.error('Pick at least one driver from My Drivers, or send to all drivers');
            return;
        }
        // "Later": post it to Delivery Requests for drivers to find
        if (formData.order_type === 'delivery' && !formData.is_instant) {
            if (!formData.preferred_date) {
                toast.error('Choose the date (or date window) for this delivery');
                return;
            }
            await postForLater();
            return;
        }

        setMatchLoading(true);
        setExcludedDrivers([]);
        setSelectedMatch(null);
        try {
            // "Now": look within 500 m first (skipped when only My Drivers are asked)
            const firstPass = formData.order_type === 'delivery' && formData.delivery_audience !== 'my_drivers' ? 0.5 : null;
            const data = await requestMatches([], firstPass);
            if (firstPass && data.match_type === 'driver_scored' && !(data.matches || []).length) {
                setWideSearchPrompt(true);    // post for later, or keep searching up to 50 km
                return;
            }
            setStep(2);
            if (data.matches?.length === 0) {
                toast.info(data.match_type === 'driver_scored'
                    ? `No available drivers within ${formatRadius(data.max_radius_km || 50)} of the pickup right now.`
                    : 'No matches found. Try adjusting your requirements.');
            }
        } catch (error) {
            handleOrderError(error, 'Failed to find matches');
        } finally {
            setMatchLoading(false);
        }
    };

    // Nobody within 500 m → keep searching outwards (1 km … 50 km)
    const searchWider = async () => {
        setWideSearchPrompt(false);
        setMatchLoading(true);
        try {
            const data = await requestMatches([]);
            setStep(2);
            if (!(data.matches || []).length) {
                toast.info(`No available drivers within ${formatRadius(data.max_radius_km || 50)} right now. You can post it for later instead.`);
            }
        } catch (error) {
            handleOrderError(error, 'Failed to find drivers');
        } finally {
            setMatchLoading(false);
        }
    };

    // "Later" (or from the 500 m pop-up): post to Delivery Requests; up to 5 drivers send offers
    const postForLater = async () => {
        const start = formData.preferred_date || new Date().toISOString().slice(0, 10);
        setMatchLoading(true);
        try {
            const res = await axios.post(`${API}/orders`, {
                ...orderPayload(),
                is_instant: false,
                auto_dispatch: false,
                preferred_date: start,
                date_window_end: formData.date_window_end || null,
            });
            setWideSearchPrompt(false);
            toast.success('Delivery posted. Drivers can now send you offers.');
            navigate(`/orders/${res.data.id}`);
        } catch (error) {
            handleOrderError(error, 'Could not post the delivery');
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
                auto_dispatch: keepSearching,
            });
            setCreatedOrder(response.data);
            setStep(4);
            response.data.dispatched_to > 0
                ? toast.success(response.data.message)
                : toast.info(response.data.message);
        } catch (error) {
            handleOrderError(error, 'Failed to create order');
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
            handleOrderError(error, 'Failed to create order');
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
                        {features.storage ? 'Create New Order' : 'Send a Delivery'}
                    </h1>
                    <p className="text-muted-foreground mt-1">
                        Tell us what's moving and where — we'll find verified riders near the pickup
                    </p>
                </div>

                {needsVerification && (
                    <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 flex flex-wrap items-center justify-between gap-3" data-testid="verify-business-banner">
                        <div className="text-sm text-amber-900">
                            <p className="font-medium">Verify your business to send deliveries</p>
                            <p>{user?.verification_status === 'under_review'
                                ? "Your documents are being reviewed — we'll notify you once approved."
                                : "It takes a few minutes: director's name and NIN. You can fill in the order meanwhile."}</p>
                        </div>
                        {user?.verification_status !== 'under_review' && (
                            <Button size="sm" onClick={() => navigate('/verification')} className="rounded-sm">Verify now</Button>
                        )}
                    </div>
                )}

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
                        {/* Order Type — storage & bundled open with launch Phase 2 */}
                        {features.storage && (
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
                        )}

                        {/* Items */}
                        <Card className="rounded-sm">
                            <CardHeader>
                                <CardTitle className="text-lg">Items</CardTitle>
                            </CardHeader>
                            <CardContent>
                                <ItemsBuilder
                                    items={formData.items}
                                    onChange={(items) => setFormData((prev) => ({ ...prev, items }))}
                                    onDraft={setItemDraft}
                                    UnitSelect={UnitComboSelect}
                                />
                            </CardContent>
                        </Card>

                        {/* Locations */}
                        <Card className="rounded-sm">
                            <CardHeader>
                                <CardTitle className="text-lg">Locations</CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-6">
                                <div className="space-y-4">
                                    <div className="flex items-center justify-between gap-2">
                                        <Label className="text-base font-medium">Pickup Location</Label>
                                        <Button type="button" variant="outline" size="sm" onClick={useMyLocation} disabled={locating} className="rounded-sm" data-testid="use-my-location">
                                            {locating ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <LocateFixed className="w-4 h-4 mr-1" />}
                                            {formData.pickup_location.lat != null ? 'Using your GPS ✓' : "I'm at the pickup"}
                                        </Button>
                                    </div>
                                    <p className="text-xs text-muted-foreground -mt-2">
                                        Optional. If you're at the pickup now, tap it so we search drivers from your exact spot (100 m, 500 m, 1 km…).
                                        Otherwise just type the address — we find it on the map for you.
                                    </p>
                                    <div className="space-y-1">
                                        <Label>Street address *</Label>
                                        <Input
                                            placeholder="e.g. 14 Allen Avenue, Ikeja"
                                            value={formData.pickup_location.address}
                                            onChange={(e) => setFormData({
                                                ...formData,
                                                pickup_location: { ...formData.pickup_location, address: e.target.value, lat: null, lng: null }
                                            })}
                                            className="rounded-sm"
                                            data-testid="pickup-address"
                                        />
                                    </div>
                                    <div className="space-y-1">
                                        <Label>
                                            Landmark <span className="text-xs font-normal text-muted-foreground">(optional, recommended)</span>
                                        </Label>
                                        <Input
                                            placeholder="e.g. Opposite First Bank / near Ikeja Underbridge"
                                            value={formData.pickup_location.landmark}
                                            onChange={(e) => setFormData({
                                                ...formData,
                                                pickup_location: { ...formData.pickup_location, landmark: e.target.value }
                                            })}
                                            className="rounded-sm"
                                            data-testid="pickup-landmark"
                                        />
                                    </div>
                                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                                        <div className="space-y-1">
                                            <Label>City / Town *</Label>
                                            <Input
                                                placeholder="e.g. Ikeja, Lekki, Wuse"
                                                value={formData.pickup_location.city}
                                                onChange={(e) => setFormData({
                                                    ...formData,
                                                    pickup_location: { ...formData.pickup_location, city: e.target.value, lat: null, lng: null }
                                                })}
                                                className="rounded-sm"
                                                data-testid="pickup-city"
                                            />
                                        </div>
                                        <div className="space-y-1">
                                            <Label>State *</Label>
                                            <Select
                                                value={formData.pickup_location.state || undefined}
                                                onValueChange={(v) => setFormData({ ...formData, pickup_location: { ...formData.pickup_location, state: v, lat: null, lng: null } })}
                                            >
                                                <SelectTrigger className="rounded-sm" data-testid="pickup-state"><SelectValue placeholder="Select state" /></SelectTrigger>
                                                <SelectContent>
                                                    {NIGERIAN_STATES.map((st) => <SelectItem key={st} value={st}>{st}</SelectItem>)}
                                                </SelectContent>
                                            </Select>
                                        </div>
                                        <div className="space-y-1">
                                            <Label>Country</Label>
                                            <Input value="Nigeria" readOnly disabled className="rounded-sm bg-muted/50" />
                                        </div>
                                    </div>
                                </div>

                                {(formData.order_type === 'delivery' || formData.order_type === 'bundled') && (
                                    <div className="space-y-4 pt-4 border-t">
                                        <Label className="text-base font-medium">Destination / Delivery Location</Label>
                                        <div className="space-y-1">
                                            <Label>Street address *</Label>
                                            <Input
                                                placeholder="e.g. 22 Ahmadu Bello Way"
                                                value={formData.delivery_location.address}
                                                onChange={(e) => setFormData({
                                                    ...formData,
                                                    delivery_location: { ...formData.delivery_location, address: e.target.value, lat: null, lng: null }
                                                })}
                                                className="rounded-sm"
                                                data-testid="delivery-address"
                                            />
                                        </div>
                                        <div className="space-y-1">
                                            <Label>
                                                Landmark <span className="text-xs font-normal text-muted-foreground">(optional, recommended)</span>
                                            </Label>
                                            <Input
                                                placeholder="e.g. Beside Shoprite / near Roundabout"
                                                value={formData.delivery_location.landmark}
                                                onChange={(e) => setFormData({
                                                    ...formData,
                                                    delivery_location: { ...formData.delivery_location, landmark: e.target.value }
                                                })}
                                                className="rounded-sm"
                                                data-testid="delivery-landmark"
                                            />
                                        </div>
                                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                                            <div className="space-y-1">
                                                <Label>City / Town *</Label>
                                                <Input
                                                    placeholder="e.g. Surulere, Gwarinpa"
                                                    value={formData.delivery_location.city}
                                                    onChange={(e) => setFormData({
                                                        ...formData,
                                                        delivery_location: { ...formData.delivery_location, city: e.target.value, lat: null, lng: null }
                                                    })}
                                                    className="rounded-sm"
                                                    data-testid="delivery-city"
                                                />
                                            </div>
                                            <div className="space-y-1">
                                                <Label>State *</Label>
                                                <Select
                                                    value={formData.delivery_location.state || undefined}
                                                    onValueChange={(v) => setFormData({ ...formData, delivery_location: { ...formData.delivery_location, state: v, lat: null, lng: null } })}
                                                >
                                                    <SelectTrigger className="rounded-sm" data-testid="delivery-state"><SelectValue placeholder="Select state" /></SelectTrigger>
                                                    <SelectContent>
                                                        {NIGERIAN_STATES.map((st) => <SelectItem key={st} value={st}>{st}</SelectItem>)}
                                                    </SelectContent>
                                                </Select>
                                            </div>
                                            <div className="space-y-1">
                                                <Label>Country</Label>
                                                <Input value="Nigeria" readOnly disabled className="rounded-sm bg-muted/50" />
                                            </div>
                                        </div>

                                        {/* Recipient — receives the 6-digit delivery code */}
                                        <RecipientSection formData={formData} setFormData={setFormData} user={user} onContactMode={setRecipientContact} />
                                        <div className={formData.recipient_is_sender ? 'hidden' : 'rounded-sm border border-dashed border-primary/30 bg-primary/5 p-4 space-y-3'}>
                                            <div>
                                                <Label className="text-sm font-medium">Recipient details</Label>
                                                <p className="text-xs text-muted-foreground">
                                                    Their name and <b>one</b> way to reach them. We use it to check if they're on strapQ and to send the 6-digit delivery code they give the driver at drop-off.
                                                </p>
                                            </div>
                                            <Input
                                                placeholder="Recipient's full name"
                                                value={formData.recipient_name}
                                                onChange={(e) => setFormData({ ...formData, recipient_name: e.target.value })}
                                                className="rounded-sm bg-background"
                                                maxLength={255}
                                                data-testid="recipient-name"
                                            />
                                            <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="How to reach the recipient">
                                                {[
                                                    { value: 'phone', label: 'Phone number', desc: 'Recommended · tracking link' },
                                                    { value: 'email', label: 'Email', desc: 'Code + tracking link by email' },
                                                ].map((opt) => (
                                                    <button key={opt.value} type="button" role="radio" aria-checked={recipientContact === opt.value}
                                                        onClick={() => {
                                                            setRecipientContact(opt.value);
                                                            setFormData((prev) => ({ ...prev, [opt.value === 'phone' ? 'recipient_email' : 'recipient_phone']: '' }));
                                                        }}
                                                        className={`p-2.5 rounded-lg border-2 text-left transition-all bg-background ${recipientContact === opt.value ? 'border-primary' : 'border-border hover:border-primary/30'}`}
                                                        data-testid={`recipient-contact-${opt.value}`}>
                                                        <span className="block text-sm font-medium">{opt.label}</span>
                                                        <span className="block text-[11px] text-muted-foreground">{opt.desc}</span>
                                                    </button>
                                                ))}
                                            </div>
                                            {recipientContact === 'phone' ? (
                                                <Input
                                                    type="tel"
                                                    inputMode="tel"
                                                    placeholder="e.g. 0803 123 4567 (WhatsApp number if possible)"
                                                    value={formData.recipient_phone}
                                                    onChange={(e) => setFormData({ ...formData, recipient_phone: e.target.value })}
                                                    className="rounded-sm bg-background"
                                                    maxLength={30}
                                                    data-testid="recipient-phone"
                                                />
                                            ) : (
                                                <Input
                                                    type="email"
                                                    placeholder="recipient@example.com"
                                                    value={formData.recipient_email}
                                                    onChange={(e) => setFormData({ ...formData, recipient_email: e.target.value })}
                                                    className="rounded-sm bg-background"
                                                    data-testid="recipient-email"
                                                />
                                            )}
                                        </div>
                                    </div>
                                )}

                                {/* Delivery Pricing Mode & Logistics Partner Selection */}
                                {(formData.order_type === 'delivery' || formData.order_type === 'bundled') && (
                                    <div className="space-y-4 pt-4 border-t">
                                        <div className="flex items-center justify-between">
                                            <Label className="text-base font-medium flex items-center gap-2">
                                                <DollarSign className="w-4 h-4 text-primary" /> Delivery Pricing & Carrier
                                            </Label>
                                            <Badge variant="outline" className="text-xs">
                                                {formData.pricing_mode === 'name_price' ? 'Name Your Price' : 'Logistics Company'}
                                            </Badge>
                                        </div>

                                        {/* Pricing Mode Toggle (logistics companies join in launch Phase 2) */}
                                        <div className={`grid gap-3 ${features.providers ? 'sm:grid-cols-2' : ''}`}>
                                            <button
                                                type="button"
                                                onClick={() => {
                                                    setFormData({ ...formData, pricing_mode: 'name_price', logistics_partner_id: '' });
                                                    setSelectedPartnerDetails(null);
                                                    setCalculatedFee(formData.offered_price || 2500);
                                                }}
                                                className={`p-4 border rounded-sm text-left transition-all ${formData.pricing_mode === 'name_price'
                                                    ? 'border-primary bg-primary/5 ring-1 ring-primary/20'
                                                    : 'hover:border-primary/50'
                                                    }`}
                                                data-testid="pricing-mode-name-price"
                                            >
                                                <div className="flex items-center justify-between mb-1">
                                                    <span className="font-semibold text-sm">Name Your Price</span>
                                                    <Badge variant="secondary" className="text-[10px]">inDrive style</Badge>
                                                </div>
                                                <p className="text-xs text-muted-foreground">
                                                    Set what you want to pay. Nearby independent drivers can accept or propose a counter-offer.
                                                </p>
                                            </button>

                                            {features.providers && (
                                                <button
                                                    type="button"
                                                    onClick={() => {
                                                        const firstPartner = logisticsPartners[0];
                                                        const cost = firstPartner ? computePartnerCost(firstPartner) : 2500;
                                                        setFormData({
                                                            ...formData,
                                                            pricing_mode: 'logistics_company',
                                                            logistics_partner_id: firstPartner?.id || '',
                                                            offered_price: cost
                                                        });
                                                        setSelectedPartnerDetails(firstPartner || null);
                                                        setCalculatedFee(cost);
                                                    }}
                                                    className={`p-4 border rounded-sm text-left transition-all ${formData.pricing_mode === 'logistics_company'
                                                        ? 'border-primary bg-primary/5 ring-1 ring-primary/20'
                                                        : 'hover:border-primary/50'
                                                        }`}
                                                    data-testid="pricing-mode-logistics-company"
                                                >
                                                    <div className="flex items-center justify-between mb-1">
                                                        <span className="font-semibold text-sm">Logistics Company</span>
                                                        <Badge variant="secondary" className="text-[10px]">Fixed rate card</Badge>
                                                    </div>
                                                    <p className="text-xs text-muted-foreground">
                                                        Select a verified logistics partner by name. Cost is calculated automatically from their rate card.
                                                    </p>
                                                </button>
                                            )}
                                        </div>

                                        {/* Name Your Price input */}
                                        {formData.pricing_mode === 'name_price' && (
                                            <div className="p-4 bg-muted/30 border rounded-sm space-y-3">
                                                <div className="flex items-center justify-between">
                                                    <Label htmlFor="offered-price" className="text-sm font-medium">Your Offer to Drivers</Label>
                                                    <span className="text-xs text-muted-foreground">Min. ₦500</span>
                                                </div>
                                                <div className="relative">
                                                    <span className="absolute left-3 top-2.5 text-muted-foreground font-semibold">₦</span>
                                                    <Input
                                                        id="offered-price"
                                                        type="number"
                                                        min="500"
                                                        step="100"
                                                        placeholder="2,500"
                                                        value={formData.offered_price || ''}
                                                        onChange={(e) => handlePriceChange(e.target.value)}
                                                        className="pl-8 rounded-sm text-lg font-bold"
                                                        data-testid="offered-price-input"
                                                    />
                                                </div>
                                                <p className="text-xs text-muted-foreground">
                                                    Fair offers get picked up faster. Riders can accept or counter-offer; you pay the rider the agreed price.
                                                </p>
                                            </div>
                                        )}

                                        {/* Vehicle requirement — e.g. a keke for bulky market goods */}
                                        <div className="space-y-2">
                                            <div className="flex items-baseline justify-between gap-2">
                                                <Label className="text-sm font-medium flex items-center gap-2"><Bike className="w-4 h-4" />Which vehicle do you need?</Label>
                                                <span className="text-xs text-muted-foreground">Pick one or more — riders with any of them get the job</span>
                                            </div>
                                            <VehicleTypePicker
                                                allowAny
                                                compact
                                                multiple
                                                value={formData.vehicle_types}
                                                onChange={(v) => setFormData({ ...formData, vehicle_types: v })}
                                            />
                                            {formData.vehicle_types.length > 1 && (
                                                <p className="text-xs text-muted-foreground" data-testid="vehicle-multi-note">
                                                    {formData.vehicle_types.length} vehicle types selected — we search from 100 m outwards (500 m, 1 km, 2 km … up to 50 km) for any of them.
                                                </p>
                                            )}
                                        </div>

                                        {/* Logistics Company selector & live cost calculator */}
                                        {formData.pricing_mode === 'logistics_company' && (
                                            <div className="space-y-3">
                                                <div className="flex items-center justify-between">
                                                    <Label className="text-sm font-medium">Choose a Logistics Partner</Label>
                                                    <span className="text-xs text-muted-foreground">
                                                        {logisticsPartners.length} partner{logisticsPartners.length === 1 ? '' : 's'} available
                                                    </span>
                                                </div>
                                                {partnersLoading ? (
                                                    <div className="p-6 text-center text-sm text-muted-foreground flex items-center justify-center gap-2">
                                                        <Loader2 className="w-4 h-4 animate-spin text-primary" /> Loading logistics partners…
                                                    </div>
                                                ) : logisticsPartners.length === 0 ? (
                                                    <div className="p-4 text-center border rounded-sm bg-muted/20 text-sm text-muted-foreground">
                                                        No active logistics companies found. You can switch to "Name Your Price" to request instant independent drivers.
                                                    </div>
                                                ) : (
                                                    <div className="grid gap-2 max-h-64 overflow-y-auto pr-1">
                                                        {logisticsPartners.map((partner) => {
                                                            const isSelected = formData.logistics_partner_id === partner.id;
                                                            const partnerCost = computePartnerCost(partner);
                                                            return (
                                                                <div
                                                                    key={partner.id}
                                                                    onClick={() => handleSelectPartner(partner)}
                                                                    className={`p-3.5 border rounded-sm cursor-pointer transition-all flex items-center justify-between ${isSelected
                                                                        ? 'border-primary bg-primary/5 ring-1 ring-primary/20 shadow-sm'
                                                                        : 'hover:border-primary/50'
                                                                        }`}
                                                                    data-testid={`partner-card-${partner.id}`}
                                                                >
                                                                    <div className="flex items-center gap-3">
                                                                        <div className="w-9 h-9 rounded-full bg-primary/10 flex items-center justify-center text-primary font-bold text-xs shrink-0">
                                                                            <Building2 className="w-4 h-4" />
                                                                        </div>
                                                                        <div>
                                                                            <div className="font-semibold text-sm flex items-center gap-2">
                                                                                {partner.business_name}
                                                                                {partner.pricing_model === 'static' ? (
                                                                                    <Badge variant="outline" className="text-[10px]">Zonal Flat</Badge>
                                                                                ) : (
                                                                                    <Badge variant="outline" className="text-[10px]">Per KM</Badge>
                                                                                )}
                                                                            </div>
                                                                            <p className="text-xs text-muted-foreground line-clamp-1">
                                                                                {partner.description || 'Verified strapQ Logistics Partner'}
                                                                            </p>
                                                                            <div className="flex items-center gap-2 mt-1 text-[11px]">
                                                                                <span className={`inline-flex items-center gap-1 ${partner.drivers_online > 0 ? 'text-emerald-700' : 'text-muted-foreground'}`}>
                                                                                    <span className={`w-1.5 h-1.5 rounded-full ${partner.drivers_online > 0 ? 'bg-emerald-500 animate-pulse' : 'bg-slate-300'}`} />
                                                                                    {partner.drivers_online || 0} of {partner.fleet_size || 0} drivers online
                                                                                </span>
                                                                                <span className="text-muted-foreground">·</span>
                                                                                <span className={partner.allow_driver_negotiation ? 'text-violet-700' : 'text-muted-foreground'} data-testid={`partner-negotiation-${partner.id}`}>
                                                                                    {partner.allow_driver_negotiation
                                                                                        ? `Drivers may counter up to +${Math.round(partner.negotiation_max_markup_pct || 0)}%`
                                                                                        : 'Fixed price'}
                                                                                </span>
                                                                            </div>
                                                                        </div>
                                                                    </div>
                                                                    <div className="text-right shrink-0">
                                                                        <div className="font-bold text-primary text-base">
                                                                            {formatNaira(partnerCost)}
                                                                        </div>
                                                                        <div className="text-[11px] text-muted-foreground">
                                                                            {partner.pricing_model === 'static' ? 'Flat rate' : `Base ₦${partner.base_drop_fee || 1000} + ₦${partner.price_per_km || 100}/km`}
                                                                        </div>
                                                                    </div>
                                                                </div>
                                                            );
                                                        })}
                                                    </div>
                                                )}

                                                {/* Live Distance & Cost Calculation Summary */}
                                                {selectedPartnerDetails && (
                                                    <div className="p-3 bg-emerald-50 rounded-sm border border-emerald-200 text-xs text-emerald-800 flex items-center justify-between">
                                                        <div className="flex items-center gap-2">
                                                            <Calculator className="w-4 h-4 text-emerald-600" />
                                                            <span>
                                                                Estimated: <strong>~{calculateEstimatedDistance()} km</strong> · Rate: <strong>{selectedPartnerDetails.pricing_model === 'static' ? 'Zonal Flat' : `₦${selectedPartnerDetails.price_per_km || 100}/km`}</strong>
                                                            </span>
                                                        </div>
                                                        <span className="font-bold text-sm text-emerald-900">
                                                            Calculated Cost: {formatNaira(calculatedFee)}
                                                        </span>
                                                    </div>
                                                )}
                                            </div>
                                        )}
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
                                                                className={`p-3 border rounded-sm text-left transition-all ${selectedItem?.name === item.name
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
                                                                className={`p-3 border rounded-sm text-left transition-all ${visualProxy?.label === proxy.label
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

                        {/* When do you need to send? + who gets the request */}
                        {formData.order_type === 'delivery' && (
                            <Card className="rounded-sm" data-testid="send-timing-card">
                                <CardHeader className="pb-3">
                                    <CardTitle className="text-lg flex items-center gap-2">
                                        <Calendar className="w-5 h-5 text-primary" /> When do you need to send?
                                    </CardTitle>
                                </CardHeader>
                                <CardContent className="space-y-5">
                                    <div className="grid sm:grid-cols-2 gap-3">
                                        {[
                                            { now: true, icon: Zap, title: 'Now', desc: 'Nearby drivers see it immediately and you wait for offers.' },
                                            { now: false, icon: Calendar, title: 'Later — choose dates', desc: 'Goes to Delivery Requests — drivers in the pickup or destination city see it and up to 5 send offers.' },
                                        ].map(({ now, icon: Icon, title, desc }) => (
                                            <button
                                                key={title}
                                                type="button"
                                                onClick={() => setFormData({
                                                    ...formData,
                                                    is_instant: now,
                                                    preferred_date: now ? formData.preferred_date : (formData.preferred_date || new Date().toISOString().slice(0, 10)),
                                                })}
                                                className={`p-4 border-2 rounded-sm text-left transition-all ${formData.is_instant === now ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/40'}`}
                                                data-testid={now ? 'timing-now' : 'timing-later'}
                                            >
                                                <div className="font-semibold text-sm flex items-center gap-1.5"><Icon className="w-4 h-4 text-primary" /> {title}</div>
                                                <p className="text-xs text-muted-foreground mt-1">{desc}</p>
                                            </button>
                                        ))}
                                    </div>

                                    {!formData.is_instant && (
                                        <div className="grid sm:grid-cols-2 gap-3 p-3 bg-muted/40 rounded-sm border">
                                            <div className="space-y-1">
                                                <Label className="text-xs">From *</Label>
                                                <Input type="date" min={new Date().toISOString().slice(0, 10)} value={formData.preferred_date}
                                                    onChange={(e) => setFormData({ ...formData, preferred_date: e.target.value })}
                                                    className="rounded-sm bg-background" data-testid="date-from" />
                                            </div>
                                            <div className="space-y-1">
                                                <Label className="text-xs">To (optional)</Label>
                                                <Input type="date" min={formData.preferred_date || undefined} value={formData.date_window_end}
                                                    onChange={(e) => setFormData({ ...formData, date_window_end: e.target.value })}
                                                    className="rounded-sm bg-background" data-testid="date-to" />
                                            </div>
                                        </div>
                                    )}

                                </CardContent>
                            </Card>
                        )}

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
                            onClick={openSendDialog}
                            className="w-full rounded-sm h-12"
                            disabled={matchLoading}
                            data-testid="find-matches-btn"
                        >
                            {matchLoading ? (
                                <Loader2 className="w-5 h-5 animate-spin" />
                            ) : formData.order_type === 'delivery' && formData.pricing_mode === 'logistics_company' ? (
                                <>
                                    <Building2 className="w-5 h-5 mr-2" />
                                    Continue with {selectedPartnerDetails?.business_name || 'Selected Partner'}
                                </>
                            ) : (
                                <>
                                    <Zap className="w-5 h-5 mr-2" />
                                    {formData.order_type === 'delivery' && !formData.is_instant ? 'Post delivery' : 'Make delivery'}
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
                                <h2 className="font-heading font-bold text-xl">
                                    Top drivers {matchMeta.radiusKm ? `within ${formatRadius(matchMeta.radiusKm)}` : `in ${matchMeta.city}`}
                                </h2>
                                <p className="text-sm text-muted-foreground mt-1">
                                    We search from 100 m outwards (500 m, 1 km, 2 km … up to 50 km) and offer the nearest riders first. Ranked by distance, rating, trust tier and reliability. All {matches.length || matchMeta.target} will be offered the job; the first to accept gets it.
                                    Remove anyone you don't want and the next best driver takes their place.
                                </p>
                            </div>
                            <Button variant="outline" onClick={() => setStep(1)} className="rounded-sm shrink-0" data-testid="cancel-results-btn">
                                Cancel &amp; edit details
                            </Button>
                        </div>

                        {/* Delivery Fare Banner */}
                        <div className="p-4 bg-primary/5 border border-primary/20 rounded-sm flex items-center justify-between">
                            <div>
                                <div className="text-xs uppercase tracking-wider text-muted-foreground font-semibold">
                                    {formData.pricing_mode === 'logistics_company' && (selectedPartnerDetails?.business_name || matchMeta?.partnerName)
                                        ? `Logistics Partner: ${selectedPartnerDetails?.business_name || matchMeta?.partnerName}`
                                        : 'Delivery Fee Offered to Drivers'}
                                </div>
                                <div className="font-heading font-bold text-2xl text-primary mt-0.5">
                                    {formatNaira(calculatedFee)}
                                </div>
                                <div className="text-xs text-muted-foreground">
                                    {formData.pricing_mode === 'logistics_company' ? 'Calculated from company rate card' : 'Driver receives this fee upon completion'}
                                </div>
                            </div>
                            <Badge className="bg-primary text-white">
                                {formData.pricing_mode === 'logistics_company' ? 'Carrier Rate' : 'Name Your Price'}
                            </Badge>
                        </div>

                        {matches.length === 0 ? (
                            <Card className="rounded-sm">
                                <CardContent className="py-12 text-center">
                                    <Truck className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                                    <h3 className="font-heading font-bold text-lg mb-2">No available drivers within {formatRadius(matchMeta.maxRadiusKm || 50)} of the pickup</h3>
                                    <p className="text-muted-foreground mb-4 max-w-md mx-auto">
                                        {excludedDrivers.length > 0
                                            ? `You've removed ${excludedDrivers.length} driver(s). No one else is available in this city right now.`
                                            : (formData.vehicle_types.length
                                                ? 'Try adding more vehicle types, or search again in a few minutes — riders come online all the time.'
                                                : 'Riders appear here when they go online near your pickup. Try again in a few minutes.')}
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
                            <div className="flex gap-2">
                                <Button variant="ghost" onClick={() => setStep(1)} className="rounded-sm">Cancel &amp; edit</Button>
                                <Button variant="outline" onClick={() => setStep(2)} className="rounded-sm">
                                    Back to Matches
                                </Button>
                            </div>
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
                                        className="grid grid-cols-2 gap-3"
                                    >
                                        {[
                                            { value: 'transfer', label: 'Bank Transfer', desc: 'Transfer to the rider' },
                                            { value: 'cash', label: 'Cash', desc: 'Pay the rider in cash' },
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
                                {isDeliveryFlow && (
                                    <>
                                        <div className="flex justify-between py-2 border-b">
                                            <span className="text-muted-foreground">Delivery Fee</span>
                                            <span className="font-heading font-bold text-base text-primary">
                                                {formatNaira(calculatedFee)}
                                            </span>
                                        </div>
                                        <div className="flex justify-between py-2 pt-4 border-t">
                                            <span className="font-medium">Total Delivery Price</span>
                                            <span className="font-heading font-bold text-xl text-primary">
                                                {formatNaira(calculatedFee)}
                                            </span>
                                        </div>
                                    </>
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

                        {isDeliveryFlow && (
                            <label className="flex items-center justify-between gap-3 rounded-sm border bg-card px-4 py-3 cursor-pointer" data-testid="keep-searching-toggle">
                                <span className="text-sm">
                                    <span className="font-medium block">Keep searching automatically</span>
                                    <span className="text-xs text-muted-foreground">
                                        {keepSearching
                                            ? 'If a driver declines or times out, we offer the next best one for you.'
                                            : 'You choose when to search for more drivers.'}
                                    </span>
                                </span>
                                <Switch checked={keepSearching} onCheckedChange={setKeepSearching} />
                            </label>
                        )}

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
                                        Confirm & notify {matches.length} driver{matches.length > 1 ? 's' : ''} ({formatNaira(calculatedFee)})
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
                            <div className="flex flex-wrap gap-2 justify-end shrink-0">
                                <WhatsAppShareButton
                                    trackingCode={createdOrder.tracking_code}
                                    recipientPhone={createdOrder.recipient_phone || formData.recipient_phone}
                                    recipientName={createdOrder.recipient_name || formData.recipient_name}
                                    size="default"
                                />
                                <Button variant="outline" onClick={() => navigate('/orders')} className="rounded-sm shrink-0">
                                    View orders
                                </Button>
                            </div>
                        </div>
                        <DriverOffersPanel orderId={createdOrder.id} />
                    </div>
                )}

                {/* Make / Post delivery: who should get the request + how you'll pay the driver */}
                <Dialog open={sendDialogOpen} onOpenChange={setSendDialogOpen}>
                    <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto" data-testid="send-dialog">
                        <DialogHeader>
                            <DialogTitle className="font-heading">{formData.is_instant ? 'Make delivery' : 'Post delivery'}</DialogTitle>
                            <DialogDescription>
                                {formData.items.length} item{formData.items.length === 1 ? '' : 's'} · {formData.pickup_location.city || 'pickup'} → {formData.delivery_location.city || 'drop-off'} · your offer ₦{Number(calculatedFee || 0).toLocaleString()}
                            </DialogDescription>
                        </DialogHeader>
                        <div className="space-y-5">
                            <div className="space-y-2">
                                <Label className="text-sm font-medium">How will you pay the driver?</Label>
                                <div className="grid grid-cols-2 gap-2" data-testid="payment-method-toggle">
                                    {[
                                        { value: 'transfer', label: 'Bank transfer', desc: 'Transfer to the driver' },
                                        { value: 'cash', label: 'Cash', desc: 'Pay the driver in cash' },
                                    ].map((opt) => (
                                        <button key={opt.value} type="button"
                                            onClick={() => setFormData((prev) => ({ ...prev, payment_method: opt.value }))}
                                            className={`p-2.5 rounded-lg border-2 text-left transition-all ${formData.payment_method === opt.value ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/30'}`}
                                            data-testid={`payment-${opt.value}`}>
                                            <span className="block text-sm font-medium">{opt.label}</span>
                                            <span className="block text-xs text-muted-foreground">{opt.desc}</span>
                                        </button>
                                    ))}
                                </div>
                                <p className="text-xs text-muted-foreground">You pay the driver directly once the price is agreed. You can switch until delivery.</p>
                            </div>
                                    <div className="space-y-2">
                                        <Label className="text-sm font-medium flex items-center gap-2">
                                            <Users className="w-4 h-4 text-primary" /> Who should get this request?
                                        </Label>
                                        <div className="grid grid-cols-3 gap-2">
                                            {[
                                                { value: 'general', label: 'All drivers' },
                                                { value: 'my_drivers', label: 'My Drivers only' },
                                                { value: 'both', label: 'My Drivers + all' },
                                            ].map((opt) => {
                                                const disabled = opt.value !== 'general' && savedDrivers.length === 0;
                                                return (
                                                    <button key={opt.value} type="button" disabled={disabled}
                                                        onClick={() => setFormData({ ...formData, delivery_audience: opt.value })}
                                                        className={`p-2.5 rounded-sm border text-xs font-medium transition-all ${formData.delivery_audience === opt.value ? 'border-primary bg-primary/10 text-primary' : 'border-border hover:border-primary/40'} ${disabled ? 'opacity-40 cursor-not-allowed' : ''}`}
                                                        data-testid={`audience-${opt.value}`}>
                                                        {opt.label}
                                                    </button>
                                                );
                                            })}
                                        </div>
                                        {savedDrivers.length === 0 ? (
                                            <p className="text-xs text-muted-foreground">After a delivery, rate the driver to add them to My Drivers.</p>
                                        ) : formData.delivery_audience !== 'general' && (
                                            <div className="flex flex-wrap gap-2 pt-1">
                                                {savedDrivers.map((d) => {
                                                    const picked = (formData.target_driver_ids || []).includes(d.driver_id);
                                                    return (
                                                        <button key={d.driver_id} type="button"
                                                            onClick={() => {
                                                                const cur = formData.target_driver_ids || [];
                                                                setFormData({ ...formData, target_driver_ids: picked ? cur.filter((x) => x !== d.driver_id) : [...cur, d.driver_id] });
                                                            }}
                                                            className={`px-3 py-1.5 rounded-full text-xs border transition-all ${picked ? 'bg-primary text-primary-foreground border-primary' : 'bg-background hover:bg-muted'}`}
                                                            data-testid={`saved-driver-${d.driver_id}`}>
                                                            {d.availability === 'available' && <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-500 mr-1.5 align-middle" />}
                                                            {d.preferred_name}
                                                            <span className="opacity-70"> · {d.availability === 'available' ? 'available' : (d.availability_label || 'offline').toLowerCase()}</span>
                                                        </button>
                                                    );
                                                })}
                                            </div>
                                        )}
                                    </div>
                        </div>
                        <DialogFooter className="flex-col sm:flex-row gap-2">
                            <Button variant="outline" onClick={() => setSendDialogOpen(false)} className="rounded-sm">Back to details</Button>
                            <Button
                                onClick={() => {
                                    if (formData.delivery_audience !== 'general' && !(formData.target_driver_ids || []).length) {
                                        toast.error('Pick at least one driver from My Drivers, or send to all drivers');
                                        return;
                                    }
                                    setSendDialogOpen(false);
                                    findMatches();
                                }}
                                disabled={matchLoading}
                                className="rounded-sm"
                                data-testid="send-confirm-btn"
                            >
                                <Zap className="w-4 h-4 mr-1.5" />{formData.is_instant ? 'Find drivers' : 'Post to Delivery Requests'}
                            </Button>
                        </DialogFooter>
                    </DialogContent>
                </Dialog>

                {/* Nobody within 500 m: post for later, keep searching (up to 50 km), or go back */}
                <Dialog open={wideSearchPrompt} onOpenChange={setWideSearchPrompt}>
                    <DialogContent className="max-w-md" data-testid="wide-search-dialog">
                        <DialogHeader>
                            <DialogTitle className="font-heading">No drivers within 500 m right now</DialogTitle>
                            <DialogDescription>
                                Keep searching further out (up to 50 km), or post it for later — it goes to Delivery Requests where drivers send you offers.
                            </DialogDescription>
                        </DialogHeader>
                        <div className="grid grid-cols-2 gap-3">
                            <div className="space-y-1">
                                <Label className="text-xs">For later — from</Label>
                                <Input type="date" min={new Date().toISOString().slice(0, 10)}
                                    value={formData.preferred_date || new Date().toISOString().slice(0, 10)}
                                    onChange={(e) => setFormData({ ...formData, preferred_date: e.target.value })} className="rounded-sm" />
                            </div>
                            <div className="space-y-1">
                                <Label className="text-xs">To (optional)</Label>
                                <Input type="date" value={formData.date_window_end}
                                    onChange={(e) => setFormData({ ...formData, date_window_end: e.target.value })} className="rounded-sm" />
                            </div>
                        </div>
                        <DialogFooter className="flex-col sm:flex-col gap-2">
                            <Button onClick={searchWider} disabled={matchLoading} className="w-full rounded-sm" data-testid="search-wider-btn">
                                {matchLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Keep searching (up to 50 km)'}
                            </Button>
                            <Button variant="outline" onClick={postForLater} disabled={matchLoading} className="w-full rounded-sm" data-testid="post-later-btn">
                                Post delivery for later
                            </Button>
                            <Button variant="ghost" onClick={() => setWideSearchPrompt(false)} className="w-full rounded-sm">
                                Cancel &amp; edit details
                            </Button>
                        </DialogFooter>
                    </DialogContent>
                </Dialog>
            </div>
        </DashboardLayout>
    );
}
