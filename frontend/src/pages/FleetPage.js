import { useState, useEffect } from "react";
import axios from "axios";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Progress } from "@/components/ui/progress";
import {
  Truck, Bike, Package, Plus, MoreVertical, MapPin, Shield, Loader2, Trash2,
  AlertTriangle, CheckCircle2, Clock, Wrench, Zap, Activity, Car, Navigation
} from "lucide-react";
import { toast } from "sonner";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DriversDispatchPanel } from "@/components/fleet/DriversDispatchPanel";
import { FleetSystemCard } from "@/components/fleet/FleetSystemCard";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const vehicleIcons = {
  truck: Truck, minivan: Truck, van: Car, tanker: Truck,
  reefer_truck: Truck, bike: Bike, tricycle: Bike, bicycle: Bike, drone: Package
};

const vehicleLabels = {
  truck: "Truck", minivan: "Minivan", van: "Van", tanker: "Tanker",
  reefer_truck: "Reefer Truck", bike: "Motorbike", tricycle: "Tricycle", bicycle: "Bicycle", drone: "Drone"
};

const statusBadge = {
  available: { cls: "bg-emerald-100 text-emerald-700 border-emerald-200", label: "Available", dot: "bg-emerald-500" },
  busy:      { cls: "bg-amber-100 text-amber-700 border-amber-200",       label: "On Job",    dot: "bg-amber-500" },
  maintenance:{ cls:"bg-red-100 text-red-700 border-red-200",             label: "Maintenance",dot:"bg-red-500" },
  offline:   { cls: "bg-slate-100 text-slate-500 border-slate-200",       label: "Offline",   dot: "bg-slate-400" },
};

const defaultForm = {
  name:"", asset_type:"truck", description:"",
  location:{ address:"", city:"", state:"" },
  wheeler_type:"", registration_number:"", vehicle_make:"", vehicle_model:"", vehicle_year:"",
  last_service_date:"", next_service_due:"",
  price_per_km:"", total_weight_kg:"", features:[]
};

const formatNaira = (a) => a ? new Intl.NumberFormat("en-NG",{style:"currency",currency:"NGN",minimumFractionDigits:0}).format(a) : null;

const isServiceDueSoon = (dateStr) => {
  if (!dateStr) return false;
  const due = new Date(dateStr);
  const diff = (due - new Date()) / (1000 * 60 * 60 * 24);
  return diff <= 14;
};

const isServiceOverdue = (dateStr) => {
  if (!dateStr) return false;
  return new Date(dateStr) < new Date();
};

export default function FleetPage() {
  const [data, setData] = useState({ vehicles: [], summary: { total:0, available:0, busy:0, maintenance:0, utilisation_pct:0 } });
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formData, setFormData] = useState(defaultForm);

  useEffect(() => { fetchFleet(); }, []);

  const fetchFleet = async () => {
    try {
      const r = await axios.get(`${API}/assets/fleet`);
      setData(r.data);
    } catch { toast.error("Failed to load fleet"); }
    finally { setLoading(false); }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.name || !formData.asset_type) { toast.error("Name and type required"); return; }
    setSubmitting(true);
    try {
      const n = (v) => v ? parseFloat(v) : null;
      const ni = (v) => v ? parseInt(v) : null;
      await axios.post(`${API}/assets`, {
        ...formData,
        wheeler_type: ni(formData.wheeler_type),
        vehicle_year: ni(formData.vehicle_year),
        price_per_km: n(formData.price_per_km),
        total_weight_kg: n(formData.total_weight_kg),
      });
      toast.success("Vehicle added to fleet!");
      setDialogOpen(false);
      setFormData(defaultForm);
      fetchFleet();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed to add vehicle"); }
    finally { setSubmitting(false); }
  };

  const handleStatus = async (id, status) => {
    try { await axios.put(`${API}/assets/${id}/status?status=${status}`); toast.success("Status updated"); fetchFleet(); }
    catch { toast.error("Failed"); }
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Remove this vehicle from fleet?")) return;
    try { await axios.delete(`${API}/assets/${id}`); toast.success("Removed"); fetchFleet(); }
    catch { toast.error("Failed"); }
  };

  const upd = (f, v) => setFormData(fd => ({ ...fd, [f]: v }));
  const updLoc = (f, v) => setFormData(fd => ({ ...fd, location: { ...fd.location, [f]: v } }));
  const { summary, vehicles } = data;

  return (
    <DashboardLayout>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="font-heading font-bold text-2xl sm:text-3xl">Fleet Management</h1>
            <p className="text-muted-foreground mt-1">Track, manage and monitor your vehicle fleet</p>
          </div>
          <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
            <DialogTrigger asChild>
              <Button className="rounded-sm bg-emerald-600 hover:bg-emerald-700">
                <Plus className="w-4 h-4 mr-2"/> Add Vehicle
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
              <DialogHeader><DialogTitle className="font-heading">Add Vehicle to Fleet</DialogTitle></DialogHeader>
              <form onSubmit={handleSubmit} className="space-y-4 mt-4">
                <div className="space-y-2"><Label>Vehicle Name *</Label>
                  <Input placeholder='e.g., "Delivery Truck #003"' value={formData.name} onChange={e=>upd("name",e.target.value)} className="rounded-sm"/></div>

                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-2"><Label>Type *</Label>
                    <Select value={formData.asset_type} onValueChange={v=>upd("asset_type",v)}>
                      <SelectTrigger className="rounded-sm"><SelectValue/></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="truck">Truck</SelectItem>
                        <SelectItem value="minivan">Minivan</SelectItem>
                        <SelectItem value="van">Van</SelectItem>
                        <SelectItem value="tanker">Tanker</SelectItem>
                        <SelectItem value="reefer_truck">Reefer Truck</SelectItem>
                        <SelectItem value="bike">Motorbike</SelectItem>
                        <SelectItem value="tricycle">Tricycle (Keke)</SelectItem>
                        <SelectItem value="bicycle">Bicycle</SelectItem>
                        <SelectItem value="drone">Drone</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2"><Label>Wheeler Type</Label>
                    <Select value={formData.wheeler_type} onValueChange={v=>upd("wheeler_type",v)}>
                      <SelectTrigger className="rounded-sm"><SelectValue placeholder="Select"/></SelectTrigger>
                      <SelectContent>{[2,3,4,6,10,18].map(n=><SelectItem key={n} value={String(n)}>{n} Wheeler</SelectItem>)}</SelectContent>
                    </Select>
                  </div>
                </div>

                <div className="space-y-2"><Label>Registration Number</Label>
                  <Input placeholder="e.g. ABC-123-XY" value={formData.registration_number} onChange={e=>upd("registration_number",e.target.value)} className="rounded-sm"/></div>

                <div className="grid grid-cols-3 gap-3">
                  {[["Make","vehicle_make","Toyota","text"],["Model","vehicle_model","Hilux","text"],["Year","vehicle_year","2022","number"]].map(([lbl,field,ph,type])=>(
                    <div key={field} className="space-y-2"><Label>{lbl}</Label>
                      <Input type={type} placeholder={ph} value={formData[field]} onChange={e=>upd(field,e.target.value)} className="rounded-sm"/></div>
                  ))}
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-2"><Label>Last Service</Label>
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

                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-2"><Label>City</Label>
                    <Input placeholder="Lagos" value={formData.location.city} onChange={e=>updLoc("city",e.target.value)} className="rounded-sm"/></div>
                  <div className="space-y-2"><Label>State</Label>
                    <Input placeholder="Lagos" value={formData.location.state} onChange={e=>updLoc("state",e.target.value)} className="rounded-sm"/></div>
                </div>

                <div className="space-y-2"><Label>Description</Label>
                  <Textarea placeholder="Additional details..." value={formData.description} onChange={e=>upd("description",e.target.value)} className="rounded-sm"/></div>

                <Button type="submit" className="w-full rounded-sm bg-emerald-600 hover:bg-emerald-700" disabled={submitting}>
                  {submitting ? <Loader2 className="w-4 h-4 animate-spin"/> : "Add to Fleet"}
                </Button>
              </form>
            </DialogContent>
          </Dialog>
        </div>

        {/* Stats Bar */}
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
          {[
            { label:"Total Vehicles", value:summary.total, icon:Truck, color:"text-slate-700", bg:"bg-slate-100" },
            { label:"Available",      value:summary.available, icon:CheckCircle2, color:"text-emerald-700", bg:"bg-emerald-100" },
            { label:"On Job",         value:summary.busy, icon:Navigation, color:"text-amber-700", bg:"bg-amber-100" },
            { label:"Maintenance",    value:summary.maintenance, icon:Wrench, color:"text-red-700", bg:"bg-red-100" },
            { label:"Utilisation",    value:`${summary.utilisation_pct}%`, icon:Activity, color:"text-blue-700", bg:"bg-blue-100" },
          ].map(({ label, value, icon:Icon, color, bg }) => (
            <Card key={label} className="rounded-sm">
              <CardContent className="p-4 flex items-center gap-3">
                <div className={`w-10 h-10 rounded-sm flex items-center justify-center ${bg}`}>
                  <Icon className={`w-5 h-5 ${color}`}/>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">{label}</p>
                  <p className={`text-xl font-bold ${color}`}>{value}</p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        {/* Utilisation Bar */}
        {summary.total > 0 && (
          <Card className="rounded-sm">
            <CardContent className="p-4">
              <div className="flex justify-between text-sm mb-2">
                <span className="font-medium">Fleet Utilisation</span>
                <span className="text-muted-foreground">{summary.busy} of {summary.total} vehicles on active jobs</span>
              </div>
              <Progress value={summary.utilisation_pct} className="h-2"/>
            </CardContent>
          </Card>
        )}

        {/* Drivers & dispatch rules (logistics companies) */}
        <DriversDispatchPanel />

        {/* Bring-your-own fleet software (Onfleet, Tookan, in-house) */}
        <FleetSystemCard />

        {/* Vehicles Grid */}
        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1,2,3].map(i=><div key={i} className="h-52 bg-muted rounded-sm animate-pulse"/>)}
          </div>
        ) : vehicles.length === 0 ? (
          <Card className="rounded-sm">
            <CardContent className="flex flex-col items-center justify-center py-12">
              <Truck className="w-12 h-12 text-muted-foreground mb-4"/>
              <h3 className="font-heading font-bold text-lg mb-2">No Vehicles in Fleet</h3>
              <p className="text-muted-foreground text-center mb-4">Add your first vehicle to start managing your fleet.</p>
              <Button className="rounded-sm bg-emerald-600 hover:bg-emerald-700" onClick={()=>setDialogOpen(true)}>
                <Plus className="w-4 h-4 mr-2"/> Add Vehicle
              </Button>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {vehicles.map(v => {
              const Icon = vehicleIcons[v.asset_type] || Truck;
              const sb = statusBadge[v.status] || statusBadge.offline;
              const overdue = isServiceOverdue(v.next_service_due);
              const dueSoon = !overdue && isServiceDueSoon(v.next_service_due);
              return (
                <Card key={v.id} className={`rounded-sm transition-shadow hover:shadow-md ${overdue ? "border-red-200 bg-red-50/30" : dueSoon ? "border-amber-200 bg-amber-50/20" : ""}`}>
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 rounded-sm bg-slate-100 flex items-center justify-center relative">
                          <Icon className="w-5 h-5 text-slate-600"/>
                          <span className={`absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full border-2 border-white ${sb.dot}`}/>
                        </div>
                        <div>
                          <CardTitle className="text-base leading-tight">{v.name}</CardTitle>
                          <p className="text-xs text-muted-foreground">
                            {vehicleLabels[v.asset_type]||v.asset_type}
                            {v.wheeler_type ? ` · ${v.wheeler_type}W` : ""}
                          </p>
                        </div>
                      </div>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button variant="ghost" size="icon" className="h-8 w-8"><MoreVertical className="w-4 h-4"/></Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onClick={()=>handleStatus(v.id,"available")}>✅ Set Available</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleStatus(v.id,"busy")}>🚚 Set On Job</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleStatus(v.id,"maintenance")}>🔧 Set Maintenance</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleStatus(v.id,"offline")}>⚫ Set Offline</DropdownMenuItem>
                          <DropdownMenuItem onClick={()=>handleDelete(v.id)} className="text-red-600">
                            <Trash2 className="w-4 h-4 mr-2"/>Remove
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex items-center justify-between">
                      <Badge variant="outline" className={`text-xs ${sb.cls}`}>{sb.label}</Badge>
                      {v.is_trusted && <Badge className="badge-gold text-xs"><Shield className="w-3 h-3 mr-1"/>Trusted</Badge>}
                    </div>

                    {/* Vehicle details */}
                    <div className="space-y-1.5 text-xs">
                      {v.registration_number && (
                        <div className="flex justify-between">
                          <span className="text-muted-foreground">Reg</span>
                          <span className="font-medium font-mono">{v.registration_number}</span>
                        </div>
                      )}
                      {(v.vehicle_make || v.vehicle_model) && (
                        <div className="flex justify-between">
                          <span className="text-muted-foreground">Vehicle</span>
                          <span className="font-medium">{[v.vehicle_make, v.vehicle_model, v.vehicle_year].filter(Boolean).join(" ")}</span>
                        </div>
                      )}
                      {v.location?.city && (
                        <div className="flex items-center gap-1 text-muted-foreground">
                          <MapPin className="w-3 h-3"/><span>{v.location.city}{v.location.state ? `, ${v.location.state}` : ""}</span>
                        </div>
                      )}
                      {v.price_per_km && (
                        <div className="flex justify-between">
                          <span className="text-muted-foreground">Rate</span>
                          <span className="font-medium">{formatNaira(v.price_per_km)}/km</span>
                        </div>
                      )}
                    </div>

                    {/* Service alert */}
                    {(overdue || dueSoon) && (
                      <div className={`flex items-center gap-2 rounded-sm px-2 py-1.5 text-xs ${overdue ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-700"}`}>
                        <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0"/>
                        <span>{overdue ? `Service OVERDUE since ${v.next_service_due}` : `Service due ${v.next_service_due}`}</span>
                      </div>
                    )}

                    {/* Job stats */}
                    <div className="pt-2 border-t grid grid-cols-3 gap-1 text-center text-xs">
                      <div>
                        <div className="font-bold text-slate-700">{v.stats?.total_jobs||0}</div>
                        <div className="text-muted-foreground">Total</div>
                      </div>
                      <div>
                        <div className="font-bold text-emerald-700">{v.stats?.completed_jobs||0}</div>
                        <div className="text-muted-foreground">Done</div>
                      </div>
                      <div>
                        <div className="font-bold text-amber-700">{v.stats?.active_jobs||0}</div>
                        <div className="text-muted-foreground">Active</div>
                      </div>
                    </div>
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
