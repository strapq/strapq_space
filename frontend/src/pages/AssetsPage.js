import { useState, useEffect } from "react";
import axios from "axios";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { useAuth } from "@/contexts/AuthContext";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Plus, Truck, Warehouse, Bike, Package, MoreVertical, MapPin, Thermometer, Shield, Loader2, Trash2, Layers, SquareStack, X } from "lucide-react";
import { toast } from "sonner";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const COMMON_ITEMS = [
  "Rice","Beans","Maize/Corn","Millet","Sorghum","Wheat","Groundnut","Palm Oil","Vegetable Oil",
  "Cassava","Yam","Potatoes","Plantain","Tomatoes","Peppers","Onions","Ginger","Garlic","Cucumber",
  "Watermelon","Oranges","Mangoes","Bananas","Pineapples","Electronics","Solar Panels",
  "Inverters & Batteries","Cartons (General)","Computers / Laptops","Mobile Phones","Appliances",
  "Textiles / Fabrics","Building Materials","Auto Parts","Pharmaceuticals","Skincare / Cosmetics",
  "Beverages","Water (Bottled)","Soft Drinks","Frozen Foods","Dairy Products","Furniture",
  "Industrial Equipment","Chemicals","Paint","Tyres"
];

const assetTypeConfig = {
  warehouse:          { label:"Warehouse",                    icon:Warehouse,   isStorage:true,  hasColdTemp:false },
  fulfillment_centre: { label:"Fulfilment Centre",            icon:Layers,      isStorage:true,  hasColdTemp:false },
  cold_storage:       { label:"Cold Storage Facility",        icon:Thermometer, isStorage:true,  hasColdTemp:true  },
  dark_store:         { label:"Dark Store",                   icon:Package,     isStorage:true,  hasColdTemp:false },
  mini_storage:       { label:"Mini Storage Room",            icon:SquareStack, isStorage:true,  hasColdTemp:false },
  truck:              { label:"Truck",                        icon:Truck,       isStorage:false, hasColdTemp:false },
  minivan:            { label:"Minivan",                      icon:Truck,       isStorage:false, hasColdTemp:false },
  van:                { label:"Van",                          icon:Truck,       isStorage:false, hasColdTemp:false },
  tanker:             { label:"Tanker",                       icon:Truck,       isStorage:false, hasColdTemp:false },
  reefer_truck:       { label:"Reefer Truck (Refrigerated)",  icon:Thermometer, isStorage:false, hasColdTemp:false },
  bike:               { label:"Motorbike",                    icon:Bike,        isStorage:false, hasColdTemp:false },
  tricycle:           { label:"Tricycle (Keke)",              icon:Bike,        isStorage:false, hasColdTemp:false },
  bicycle:            { label:"Bicycle",                      icon:Bike,        isStorage:false, hasColdTemp:false },
  drone:              { label:"Drone",                        icon:Package,     isStorage:false, hasColdTemp:false },
};

const formatNaira = (a) => new Intl.NumberFormat("en-NG",{style:"currency",currency:"NGN",minimumFractionDigits:0}).format(a);

const defaultForm = {
  name:"", asset_type:"",
  location:{ address:"", city:"", state:"", lat:9.082, lng:8.6753 },
  length_m:"", width_m:"", height_m:"",
  floor_area_sqm:"", volume_cbm:"", total_weight_kg:"", capacity_mt:"",
  allowed_items:[],
  price_per_km:"", price_per_day:"", price_per_slot:"",
  description:"", features:[], storage_category:"", perishable_type:"", temperature:"",
  wheeler_type:"", registration_number:"", vehicle_make:"", vehicle_model:"", vehicle_year:"",
  last_service_date:"", next_service_due:""
};

const statusColor = {
  available:"bg-emerald-50 text-emerald-700 border-emerald-200",
  busy:"bg-amber-50 text-amber-700 border-amber-200",
  maintenance:"bg-red-50 text-red-700 border-red-200",
  offline:"bg-slate-50 text-slate-500 border-slate-200"
};

export default function AssetsPage() {
  const { user } = useAuth();
  const [assets, setAssets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formData, setFormData] = useState(defaultForm);
  const [itemSearch, setItemSearch] = useState("");
  const [showItemDropdown, setShowItemDropdown] = useState(false);

  useEffect(() => { fetchAssets(); }, []);

  const fetchAssets = async () => {
    try {
      const r = await axios.get(`${API}/assets/my`);
      setAssets(r.data);
    } catch { toast.error("Failed to load assets"); }
    finally { setLoading(false); }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.name || !formData.asset_type || !formData.location.city) {
      toast.error("Please fill name, type and city");
      return;
    }
    setSubmitting(true);
    try {
      const n = (v) => v ? parseFloat(v) : null;
      const ni = (v) => v ? parseInt(v) : null;
      const payload = {
        ...formData,
        price_per_km:n(formData.price_per_km), price_per_day:n(formData.price_per_day),
        price_per_slot:n(formData.price_per_slot), temperature:n(formData.temperature),
        wheeler_type:ni(formData.wheeler_type), vehicle_year:ni(formData.vehicle_year),
        length_m:n(formData.length_m), width_m:n(formData.width_m), height_m:n(formData.height_m),
        floor_area_sqm:n(formData.floor_area_sqm), volume_cbm:n(formData.volume_cbm),
        total_weight_kg:n(formData.total_weight_kg), capacity_mt:n(formData.capacity_mt),
      };
      await axios.post(`${API}/assets`, payload);
      toast.success("Asset added successfully!");
      setDialogOpen(false);
      fetchAssets();
      setFormData(defaultForm);
    } catch (err) { toast.error(err.response?.data?.detail || "Failed to add asset"); }
    finally { setSubmitting(false); }
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Delete this asset?")) return;
    try { await axios.delete(`${API}/assets/${id}`); toast.success("Deleted"); fetchAssets(); }
    catch { toast.error("Failed to delete"); }
  };

  const handleStatus = async (id, status) => {
    try { await axios.put(`${API}/assets/${id}/status?status=${status}`); toast.success("Status updated"); fetchAssets(); }
    catch { toast.error("Failed to update status"); }
  };

  const toggleItem = (item) => {
    const cur = formData.allowed_items;
    setFormData({ ...formData, allowed_items: cur.includes(item) ? cur.filter(i=>i!==item) : [...cur, item] });
  };

  const filteredItems = COMMON_ITEMS.filter(i => i.toLowerCase().includes(itemSearch.toLowerCase()) && !formData.allowed_items.includes(i));
  const cfg = assetTypeConfig[formData.asset_type] || {};
  const isStorage = cfg.isStorage;
  const isVehicle = !isStorage && !!formData.asset_type;

  const upd = (field, val) => setFormData(f => ({ ...f, [field]: val }));
  const updLoc = (field, val) => setFormData(f => ({ ...f, location: { ...f.location, [field]: val } }));

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="font-heading font-bold text-2xl sm:text-3xl" data-testid="assets-title">My Assets</h1>
            <p className="text-muted-foreground mt-1">Manage storage facilities and fleet vehicles</p>
          </div>
          <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
            <DialogTrigger asChild>
              <Button className="rounded-sm bg-emerald-600 hover:bg-emerald-700" data-testid="add-asset-dialog-btn">
                <Plus className="w-4 h-4 mr-2" /> Add Asset
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
              <DialogHeader><DialogTitle className="font-heading">Add New Asset</DialogTitle></DialogHeader>
              <form onSubmit={handleSubmit} className="space-y-5 mt-4">

                <div className="space-y-2">
                  <Label>Asset Name *</Label>
                  <Input placeholder='e.g., "Main Warehouse — Kano" or "Truck #007"' value={formData.name}
                    onChange={e=>upd("name",e.target.value)} className="rounded-sm" data-testid="asset-name-input"/>
                </div>

                <div className="space-y-2">
                  <Label>Asset Type *</Label>
                  <Select value={formData.asset_type} onValueChange={v=>upd("asset_type",v)}>
                    <SelectTrigger className="rounded-sm" data-testid="asset-type-select"><SelectValue placeholder="Select type"/></SelectTrigger>
                    <SelectContent>
                      <div className="px-2 py-1 text-xs font-semibold text-muted-foreground uppercase">Storage Facilities</div>
                      <SelectItem value="warehouse">Warehouse</SelectItem>
                      <SelectItem value="fulfillment_centre">Fulfilment Centre</SelectItem>
                      <SelectItem value="cold_storage">Cold Storage Facility</SelectItem>
                      <SelectItem value="dark_store">Dark Store</SelectItem>
                      <SelectItem value="mini_storage">Mini Storage Room</SelectItem>
                      <div className="px-2 py-1 text-xs font-semibold text-muted-foreground uppercase mt-1">Fleet Vehicles</div>
                      <SelectItem value="truck">Truck</SelectItem>
                      <SelectItem value="minivan">Minivan</SelectItem>
                      <SelectItem value="van">Van</SelectItem>
                      <SelectItem value="tanker">Tanker</SelectItem>
                      <SelectItem value="reefer_truck">Reefer Truck (Refrigerated)</SelectItem>
                      <SelectItem value="bike">Motorbike</SelectItem>
                      <SelectItem value="tricycle">Tricycle (Keke)</SelectItem>
                      <SelectItem value="bicycle">Bicycle</SelectItem>
                      <SelectItem value="drone">Drone</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                {isStorage && (<>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2"><Label>Storage Category</Label>
                      <Select value={formData.storage_category} onValueChange={v=>upd("storage_category",v)}>
                        <SelectTrigger className="rounded-sm"><SelectValue placeholder="Category"/></SelectTrigger>
                        <SelectContent>
                          <SelectItem value="agricultural">Agricultural</SelectItem>
                          <SelectItem value="non_agricultural">Non-Agricultural</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-2"><Label>Perishability</Label>
                      <Select value={formData.perishable_type} onValueChange={v=>upd("perishable_type",v)}>
                        <SelectTrigger className="rounded-sm"><SelectValue placeholder="Type"/></SelectTrigger>
                        <SelectContent>
                          <SelectItem value="perishable">Perishable</SelectItem>
                          <SelectItem value="non_perishable">Non-Perishable</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                  </div>

                  <div><Label className="mb-2 block">Dimensions (metres)</Label>
                    <div className="grid grid-cols-3 gap-3">
                      {[["Length","length_m","20"],["Width","width_m","15"],["Height","height_m","6"]].map(([lbl,field,ph])=>(
                        <div key={field} className="space-y-1">
                          <p className="text-xs text-muted-foreground">{lbl} (m)</p>
                          <Input type="number" placeholder={`e.g. ${ph}`} value={formData[field]} onChange={e=>upd(field,e.target.value)} className="rounded-sm"/>
                        </div>
                      ))}
                    </div>
                    <p className="text-xs text-muted-foreground mt-1.5">Floor area and volume auto-calculated from L x W x H</p>
                  </div>

                  <div className="rounded-lg border bg-muted/30 p-4 space-y-3">
                    <p className="text-sm font-semibold flex items-center gap-2"><Layers className="w-4 h-4 text-emerald-600"/>Capacity — Three Measurements</p>
                    <div className="grid grid-cols-3 gap-3">
                      {[["Floor Area (m²)","floor_area_sqm","auto"],["Volume (m³)","volume_cbm","auto"],["Weight (MT)","capacity_mt","50"]].map(([lbl,field,ph])=>(
                        <div key={field} className="space-y-1">
                          <p className="text-xs text-muted-foreground font-medium">{lbl}</p>
                          <Input type="number" placeholder={ph} value={formData[field]} onChange={e=>upd(field,e.target.value)} className="rounded-sm"/>
                        </div>
                      ))}
                    </div>
                    <div className="space-y-1">
                      <p className="text-xs text-muted-foreground font-medium">Weight Capacity (kg) — for lighter loads</p>
                      <Input type="number" placeholder="e.g. 10000" value={formData.total_weight_kg} onChange={e=>upd("total_weight_kg",e.target.value)} className="rounded-sm"/>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <Label>Items That Can Be Stored</Label>
                    {formData.allowed_items.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 mb-2">
                        {formData.allowed_items.map(item=>(
                          <Badge key={item} variant="secondary" className="gap-1 pr-1">
                            {item}
                            <button type="button" onClick={()=>toggleItem(item)} className="hover:text-red-500"><X className="w-3 h-3"/></button>
                          </Badge>
                        ))}
                      </div>
                    )}
                    <div className="relative">
                      <Input placeholder="Search items or type custom..." value={itemSearch}
                        onChange={e=>{setItemSearch(e.target.value);setShowItemDropdown(true);}}
                        onFocus={()=>setShowItemDropdown(true)} className="rounded-sm"/>
                      {showItemDropdown && (
                        <div className="absolute top-full left-0 right-0 z-50 bg-card border rounded-sm shadow-lg max-h-48 overflow-y-auto mt-1">
                          {filteredItems.length===0 && itemSearch && (
                            <button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-accent"
                              onClick={()=>{toggleItem(itemSearch);setItemSearch("");setShowItemDropdown(false);}}>
                              + Add "{itemSearch}" as custom item
                            </button>
                          )}
                          {filteredItems.map(item=>(
                            <button key={item} type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-accent"
                              onClick={()=>{toggleItem(item);setItemSearch("");setShowItemDropdown(false);}}>
                              {item}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                    <p className="text-xs text-muted-foreground">Select all item types this facility can accept</p>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2"><Label>Price per Day (₦)</Label>
                      <Input type="number" placeholder="5000" value={formData.price_per_day} onChange={e=>upd("price_per_day",e.target.value)} className="rounded-sm"/></div>
                    <div className="space-y-2"><Label>Price per Slot (₦)</Label>
                      <Input type="number" placeholder="500" value={formData.price_per_slot} onChange={e=>upd("price_per_slot",e.target.value)} className="rounded-sm"/></div>
                  </div>

                  {cfg.hasColdTemp && (
                    <div className="space-y-2"><Label>Temperature (°C)</Label>
                      <Input type="number" placeholder="-18" value={formData.temperature} onChange={e=>upd("temperature",e.target.value)} className="rounded-sm"/></div>
                  )}
                </>)}

                {isVehicle && (<>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2"><Label>Wheeler Type</Label>
                      <Select value={formData.wheeler_type} onValueChange={v=>upd("wheeler_type",v)}>
                        <SelectTrigger className="rounded-sm"><SelectValue placeholder="Select"/></SelectTrigger>
                        <SelectContent>{[2,3,4,6,10,18].map(n=><SelectItem key={n} value={String(n)}>{n} Wheeler</SelectItem>)}</SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-2"><Label>Reg. Number</Label>
                      <Input placeholder="e.g. ABC-123-XY" value={formData.registration_number} onChange={e=>upd("registration_number",e.target.value)} className="rounded-sm"/></div>
                  </div>
                  <div className="grid grid-cols-3 gap-3">
                    {[["Make","vehicle_make","Toyota"],["Model","vehicle_model","Hilux"],["Year","vehicle_year","2022"]].map(([lbl,field,ph])=>(
                      <div key={field} className="space-y-2"><Label>{lbl}</Label>
                        <Input type={field==="vehicle_year"?"number":"text"} placeholder={ph} value={formData[field]} onChange={e=>upd(field,e.target.value)} className="rounded-sm"/></div>
                    ))}
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2"><Label>Last Service Date</Label>
                      <Input type="date" value={formData.last_service_date} onChange={e=>upd("last_service_date",e.target.value)} className="rounded-sm"/></div>
                    <div className="space-y-2"><Label>Next Service Due</Label>
                      <Input type="date" value={formData.next_service_due} onChange={e=>upd("next_service_due",e.target.value)} className="rounded-sm"/></div>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2"><Label>Price per KM (₦)</Label>
                      <Input type="number" placeholder="150" value={formData.price_per_km} onChange={e=>upd("price_per_km",e.target.value)} className="rounded-sm"/></div>
                    <div className="space-y-2"><Label>Load Capacity (kg)</Label>
                      <Input type="number" placeholder="1000" value={formData.total_weight_kg} onChange={e=>upd("total_weight_kg",e.target.value)} className="rounded-sm"/></div>
                  </div>
                </>)}

                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-2"><Label>City *</Label>
                    <Input placeholder="Lagos" value={formData.location.city} onChange={e=>updLoc("city",e.target.value)} className="rounded-sm" data-testid="asset-city-input"/></div>
                  <div className="space-y-2"><Label>State</Label>
                    <Input placeholder="Lagos" value={formData.location.state} onChange={e=>updLoc("state",e.target.value)} className="rounded-sm"/></div>
                </div>
                <div className="space-y-2"><Label>Address</Label>
                  <Input placeholder="123 Industrial Avenue" value={formData.location.address} onChange={e=>updLoc("address",e.target.value)} className="rounded-sm"/></div>
                <div className="space-y-2"><Label>Description</Label>
                  <Textarea placeholder="Additional details..." value={formData.description} onChange={e=>upd("description",e.target.value)} className="rounded-sm"/></div>

                <Button type="submit" className="w-full rounded-sm bg-emerald-600 hover:bg-emerald-700" disabled={submitting} data-testid="asset-submit-btn">
                  {submitting ? <Loader2 className="w-4 h-4 animate-spin"/> : "Add Asset"}
                </Button>
              </form>
            </DialogContent>
          </Dialog>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1,2,3].map(i=><div key={i} className="h-48 bg-muted rounded-sm animate-pulse"/>)}
          </div>
        ) : assets.length === 0 ? (
          <Card className="rounded-sm">
            <CardContent className="flex flex-col items-center justify-center py-12">
              <Warehouse className="w-12 h-12 text-muted-foreground mb-4"/>
              <h3 className="font-heading font-bold text-lg mb-2">No Assets Yet</h3>
              <p className="text-muted-foreground text-center mb-4">Add your first storage facility or fleet vehicle.</p>
              <Button className="rounded-sm bg-emerald-600 hover:bg-emerald-700" onClick={()=>setDialogOpen(true)}>
                <Plus className="w-4 h-4 mr-2"/> Add Your First Asset
              </Button>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {assets.map(asset => {
              const acfg = assetTypeConfig[asset.asset_type] || { label:asset.asset_type, icon:Package, isStorage:false };
              const Icon = acfg.icon;
              return (
                <Card key={asset.id} className="rounded-sm asset-card" data-testid="asset-card">
                  <CardHeader className="pb-3">
                    <div className="flex items-start justify-between">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 rounded-sm bg-emerald-100 flex items-center justify-center">
                          <Icon className="w-5 h-5 text-emerald-600"/>
                        </div>
                        <div>
                          <CardTitle className="text-base">{asset.name}</CardTitle>
                          <p className="text-sm text-muted-foreground">
                            {acfg.label}{asset.wheeler_type ? ` (${asset.wheeler_type}W)` : ""}
                          </p>
                        </div>
                      </div>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button variant="ghost" size="icon" className="h-8 w-8"><MoreVertical className="w-4 h-4"/></Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onClick={()=>handleStatus(asset.id,"available")}>Set Available</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleStatus(asset.id,"busy")}>Set Busy</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleStatus(asset.id,"maintenance")}>Set Maintenance</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleStatus(asset.id,"offline")}>Set Offline</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleDelete(asset.id)} className="text-red-600">
                            <Trash2 className="w-4 h-4 mr-2"/>Delete
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {asset.location && (
                      <div className="flex items-center gap-2 text-sm">
                        <MapPin className="w-4 h-4 text-muted-foreground"/>
                        <span>{asset.location.city}{asset.location.state ? `, ${asset.location.state}` : ""}</span>
                      </div>
                    )}
                    <div className="flex items-center justify-between">
                      <Badge variant="outline" className={statusColor[asset.status]||""}>{asset.status}</Badge>
                      {asset.is_trusted && <Badge className="badge-gold"><Shield className="w-3 h-3 mr-1"/>Trusted</Badge>}
                    </div>

                    {acfg.isStorage && (
                      <div className="pt-2 border-t space-y-2">
                        <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">Capacity</p>
                        <div className="grid grid-cols-3 gap-1 text-xs">
                          {asset.floor_area_sqm > 0 && (
                            <div className="text-center bg-emerald-50 rounded p-1.5">
                              <div className="font-semibold text-emerald-700">{asset.floor_area_sqm} m²</div>
                              <div className="text-muted-foreground">Floor</div>
                            </div>
                          )}
                          {asset.volume_cbm > 0 && (
                            <div className="text-center bg-blue-50 rounded p-1.5">
                              <div className="font-semibold text-blue-700">{asset.volume_cbm} m³</div>
                              <div className="text-muted-foreground">Volume</div>
                            </div>
                          )}
                          {asset.capacity_mt > 0 ? (
                            <div className="text-center bg-purple-50 rounded p-1.5">
                              <div className="font-semibold text-purple-700">{asset.capacity_mt} MT</div>
                              <div className="text-muted-foreground">Weight</div>
                            </div>
                          ) : asset.total_weight_kg > 0 ? (
                            <div className="text-center bg-slate-50 rounded p-1.5">
                              <div className="font-semibold">{asset.total_weight_kg} kg</div>
                              <div className="text-muted-foreground">Weight</div>
                            </div>
                          ) : null}
                        </div>
                        {asset.total_slots > 0 && (
                          <div>
                            <div className="flex justify-between text-xs text-muted-foreground mb-1">
                              <span>{asset.available_slots} slots free</span>
                              <span>{asset.total_slots} total</span>
                            </div>
                            <div className="h-1.5 bg-muted rounded-full overflow-hidden">
                              <div className="h-full bg-emerald-500 rounded-full"
                                style={{width:`${Math.round((asset.available_slots/asset.total_slots)*100)}%`}}/>
                            </div>
                          </div>
                        )}
                        {asset.allowed_items?.length > 0 && (
                          <div className="flex flex-wrap gap-1">
                            {asset.allowed_items.slice(0,3).map(i=><Badge key={i} variant="outline" className="text-xs">{i}</Badge>)}
                            {asset.allowed_items.length>3 && <Badge variant="outline" className="text-xs">+{asset.allowed_items.length-3} more</Badge>}
                          </div>
                        )}
                      </div>
                    )}

                    {!acfg.isStorage && asset.total_weight_kg > 0 && (
                      <div className="flex justify-between text-sm pt-2 border-t">
                        <span className="text-muted-foreground">Load</span>
                        <span className="font-medium">{asset.total_weight_kg} kg</span>
                      </div>
                    )}
                    {asset.registration_number && (
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Reg.</span>
                        <span className="font-medium">{asset.registration_number}</span>
                      </div>
                    )}
                    {asset.price_per_km && (
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Rate</span>
                        <span className="font-medium">{formatNaira(asset.price_per_km)}/km</span>
                      </div>
                    )}
                    {asset.price_per_day && (
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Rate</span>
                        <span className="font-medium">{formatNaira(asset.price_per_day)}/day</span>
                      </div>
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
