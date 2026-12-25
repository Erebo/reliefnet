import React, { useEffect, useState } from 'react';
import { 
  Truck, 
  CheckCircle2, 
  Building, 
  Plus, 
  Phone, 
  Mail, 
  Package, 
  Users, 
  ArrowRight,
  ShieldCheck,
  Droplet,
  Layers,
  MapPin,
  Clock,
  Sparkles,
  Search,
  Send
} from 'lucide-react';
import { apiClient } from '../api/client';
import { ReliefAssignment, AssignmentStatus, ReliefProvider, Institution, ResourceCategory } from '../types';
import { StatusBadge } from '../components/ui/StatusBadge';
import { InlineErrorAlert } from '../components/ui/InlineErrorAlert';
import { formatDate, getApiErrorMessage } from '../lib/utils';
import { availableStock, buildAllocation } from '../lib/inventory';
import { Modal } from '../components/ui/Modal';

export const OperationsPage: React.FC = () => {
  const [providers, setProviders] = useState<ReliefProvider[]>([]);
  const [assignments, setAssignments] = useState<ReliefAssignment[]>([]);
  const [institutions, setInstitutions] = useState<Institution[]>([]);
  const [activeTab, setActiveTab] = useState<'ALL' | 'ACTIVE' | 'DELIVERED'>('ALL');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Add Provider Modal
  const [addProviderOpen, setAddProviderOpen] = useState(false);
  const [addProviderError, setAddProviderError] = useState<string | null>(null);
  const [newOrgName, setNewOrgName] = useState('');
  const [newContactName, setNewContactName] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newProviderType, setNewProviderType] = useState<'GOV' | 'INGO' | 'LOCAL_NGO' | 'VOLUNTEER'>('LOCAL_NGO');

  // Quick Dispatch Modal
  const [dispatchModalOpen, setDispatchModalOpen] = useState(false);
  const [dispatchError, setDispatchError] = useState<string | null>(null);
  const [selectedProviderId, setSelectedProviderId] = useState<number>(1);
  const [targetInstitutionId, setTargetInstitutionId] = useState<number>(0);
  const [targetHouseholds, setTargetHouseholds] = useState(142);
  const [foodPacks, setFoodPacks] = useState(300);
  const [waterLiters, setWaterLiters] = useState(500);
  const [medKits, setMedKits] = useState(50);
  const selectedProvider = providers.find(p => p.id === selectedProviderId);
  const allocation = buildAllocation(selectedProvider, { food: foodPacks, water: waterLiters, medicine: medKits });

  // Add Stock Modal
  const [stockProvider, setStockProvider] = useState<ReliefProvider | null>(null);
  const [stockError, setStockError] = useState<string | null>(null);
  const [stockCategory, setStockCategory] = useState<ResourceCategory>('FOOD');
  const [stockItemName, setStockItemName] = useState('');
  const [stockQuantity, setStockQuantity] = useState(100);
  const [stockUnit, setStockUnit] = useState('packages');

  // Delivery Modal
  const [deliveryModalOpen, setDeliveryModalOpen] = useState(false);
  const [deliveryError, setDeliveryError] = useState<string | null>(null);
  const [selectedAssignment, setSelectedAssignment] = useState<ReliefAssignment | null>(null);
  const [peopleServed, setPeopleServed] = useState(550);
  const [householdsServed, setHouseholdsServed] = useState(142);
  const [distPoint, setDistPoint] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [provRes, asgRes, instRes] = await Promise.all([
        apiClient.get<ReliefProvider[]>('/providers'),
        apiClient.get<ReliefAssignment[]>('/assignments'),
        apiClient.get<Institution[]>('/institutions', { params: { limit: 200 } }),
      ]);
      const provData = Array.isArray(provRes.data) ? provRes.data : [];
      const asgData = Array.isArray(asgRes.data) ? asgRes.data : [];
      const instData = Array.isArray(instRes.data) ? instRes.data : [];

      setProviders(provData);
      setAssignments(asgData);
      setInstitutions(instData);

      if (provData.length > 0 && !provData.some(p => p.id === selectedProviderId)) {
        setSelectedProviderId(provData[0].id);
      }
      if (instData.length > 0 && !instData.some(i => i.id === targetInstitutionId)) {
        setTargetInstitutionId(instData[0].id);
      }
    } catch (err) {
      setLoadError(getApiErrorMessage(err, 'Failed to load operational data from the backend.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchData();
  }, []);

  const handleUpdateStatus = async (id: number, newStatus: AssignmentStatus) => {
    setLoadError(null);
    try {
      const res = await apiClient.patch<ReliefAssignment>(`/assignments/${id}/status`, { status: newStatus });
      setAssignments(prev => prev.map(a => (a.id === id ? res.data : a)));
      setActionSuccess(`Operation #${id} status updated to ${res.data.status}.`);
    } catch (err) {
      setLoadError(getApiErrorMessage(err, `Failed to update status for Operation #${id}.`));
    }
  };

  const submitAddProvider = async () => {
    setSubmitting(true);
    setAddProviderError(null);
    try {
      const res = await apiClient.post<ReliefProvider>('/providers', {
        name: newOrgName,
        type: newProviderType,
        contact_person: newContactName,
        phone: newPhone,
        email: newEmail || undefined,
        is_demo_data: false,
      });
      setProviders(prev => [res.data, ...prev]);
      setSelectedProviderId(res.data.id);
      setAddProviderOpen(false);
      setNewOrgName('');
      setNewContactName('');
      setNewPhone('');
      setNewEmail('');
      setNewProviderType('LOCAL_NGO');
      setActionSuccess(`Registered relief provider "${res.data.name}".`);
    } catch (err) {
      setAddProviderError(getApiErrorMessage(err, 'Failed to register relief provider.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddProvider = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitAddProvider();
  };

  const submitAddStock = async () => {
    if (!stockProvider) return;
    setSubmitting(true);
    setStockError(null);
    try {
      await apiClient.post(`/providers/${stockProvider.id}/resources`, {
        category: stockCategory,
        item_name: stockItemName,
        available_qty: stockQuantity,
        unit: stockUnit,
      });
      setActionSuccess(`Added ${stockQuantity} ${stockUnit} of ${stockItemName} to ${stockProvider.name}.`);
      setStockProvider(null);
      setStockItemName('');
      await fetchData();
    } catch (err) {
      setStockError(getApiErrorMessage(err, 'Failed to add stock.'));
    } finally {
      setSubmitting(false);
    }
  };

  const submitCreateDispatch = async () => {
    const targetInst = institutions.find(i => i.id === targetInstitutionId);
    if (!targetInst) {
      setDispatchError('Please select a valid target institution.');
      return;
    }
    setSubmitting(true);
    setDispatchError(null);
    try {
      const res = await apiClient.post<ReliefAssignment>('/assignments', {
        provider_id: selectedProviderId,
        destination_division: targetInst.division,
        destination_district: targetInst.district,
        destination_upazila: targetInst.upazila,
        destination_union: targetInst.union || undefined,
        destination_locality: targetInst.name,
        destination_lat: targetInst.latitude,
        destination_lon: targetInst.longitude,
        target_households: targetHouseholds,
        target_people: targetHouseholds * 4,
        allocated_resources: JSON.stringify(allocation),
        notes: `Dispatched to ${targetInst.name} (${targetInst.upazila}, ${targetInst.district}).`,
      });
      setAssignments(prev => [res.data, ...prev]);
      setDispatchModalOpen(false);
      setActionSuccess(`Operation #${res.data.id} created and provider notified for ${res.data.destination_upazila}, ${res.data.destination_district}.`);
      await fetchData();
    } catch (err) {
      setDispatchError(getApiErrorMessage(err, 'Failed to notify provider and create assignment.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateDispatch = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitCreateDispatch();
  };

  const handleOpenDeliveryModal = (asg: ReliefAssignment) => {
    const hh = asg.target_households || 1;
    setSelectedAssignment(asg);
    setHouseholdsServed(hh);
    setPeopleServed(asg.target_people || hh * 4);
    setDistPoint(asg.destination_locality || `${asg.destination_upazila} Relief Center`);
    setDeliveryError(null);
    setDeliveryModalOpen(true);
  };

  const submitConfirmDelivery = async () => {
    if (!selectedAssignment) return;
    setSubmitting(true);
    setDeliveryError(null);

    try {
      const res = await apiClient.post('/deliveries', {
        assignment_id: selectedAssignment.id,
        people_served: peopleServed,
        households_served: householdsServed,
        proof_notes: 'Ground distribution verified with local institution coordinator.',
        distribution_point: distPoint,
        status: 'DELIVERED',
      });
      const confirmedStatus: AssignmentStatus = res.data?.status || 'DELIVERED';
      setAssignments(prev =>
        prev.map(a => (a.id === selectedAssignment.id ? { ...a, status: confirmedStatus } : a))
      );
      setDeliveryModalOpen(false);
      setActionSuccess(`Delivery confirmed for Operation #${selectedAssignment.id} (${householdsServed} households served).`);
      await fetchData();
    } catch (err) {
      setDeliveryError(getApiErrorMessage(err, 'Failed to confirm ground delivery.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmDelivery = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitConfirmDelivery();
  };

  // Filtered assignments
  const safeAssignments = Array.isArray(assignments) ? assignments : [];
  const filteredAssignments = safeAssignments.filter(a => {
    if (activeTab === 'ACTIVE') return a.status !== 'DELIVERED' && a.status !== 'CANCELLED';
    if (activeTab === 'DELIVERED') return a.status === 'DELIVERED';
    return true;
  });

  return (
    <div className="space-y-8 max-w-6xl mx-auto py-2">
      {/* 🚀 Header & Action Controls */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-black text-slate-900 tracking-tight">
              Relief Operations & Provider Registry
            </h1>
            <span className="px-2 py-0.5 bg-emerald-100 text-emerald-800 rounded-full text-[10px] font-bold">
              COORDINATION ACTIVE
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Certified humanitarian providers, live convoy logistics, and cargo manifests.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={() => {
              setAddProviderError(null);
              setAddProviderOpen(true);
            }}
            className="px-3.5 py-2 border border-slate-300 hover:bg-slate-50 text-slate-700 rounded-lg text-xs font-bold flex items-center gap-1.5 transition-colors shadow-sm"
          >
            <Plus className="w-3.5 h-3.5 text-slate-600" />
            <span>Add Provider</span>
          </button>

          <button
            onClick={() => {
              setDispatchError(null);
              setDispatchModalOpen(true);
            }}
            className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-md shadow-slate-900/10 hover:scale-105 transition-all"
          >
            <Send className="w-4 h-4 text-sky-400" />
            <span>Notify Provider</span>
          </button>
        </div>
      </div>

      {loadError && (
        <InlineErrorAlert
          message={loadError}
          onRetry={() => void fetchData()}
          disabled={loading}
        />
      )}

      {actionSuccess && (
        <div
          role="status"
          className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-800 font-semibold flex items-center justify-between gap-2"
        >
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
            {actionSuccess}
          </span>
          <button
            type="button"
            onClick={() => setActionSuccess(null)}
            className="text-emerald-700 hover:text-emerald-900 text-[11px] font-bold"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* 🏢 SECTION 1: Relief Providers Fleet */}
      <section className="space-y-3.5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider">
              Humanitarian Relief Providers ({providers.length})
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Partner organizations with live double-entry stock ledgers (available, reserved, delivered).
            </p>
          </div>
          <span className="text-[10px] font-mono text-slate-500">LIVE DB LEDGER</span>
        </div>

        {loading && providers.length === 0 ? (
          <div className="p-8 bg-white border border-slate-200 rounded-xl text-center text-xs text-slate-500">
            Loading relief providers and stock ledgers…
          </div>
        ) : providers.length === 0 ? (
          <div className="p-8 bg-white border border-slate-200 rounded-xl text-center text-xs text-slate-500">
            No relief providers registered in the database yet.
          </div>
        ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {providers.map((p) => {
            const activeCount = safeAssignments.filter(a => a.provider_id === p.id && a.status !== 'DELIVERED' && a.status !== 'CANCELLED').length;
            const resources = Array.isArray(p.resources) ? p.resources : [];
            const latestStockUpdate = resources.reduce<string | null>((latest, r) => {
              if (!r.last_updated) return latest;
              return !latest || r.last_updated > latest ? r.last_updated : latest;
            }, p.updated_at || null);

            return (
              <div 
                key={p.id}
                className="bg-white border border-slate-200 hover:border-slate-300 rounded-xl p-4 shadow-sm hover:shadow-md transition-all flex flex-col justify-between space-y-4"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-slate-900 leading-snug">{p.name}</h3>
                      <div className="text-xs text-slate-500 flex items-center gap-1 mt-0.5">
                        <Users className="w-3 h-3 text-slate-400" />
                        <span>Lead: {p.contact_person || 'Not specified'}</span>
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-1 flex-shrink-0">
                      <span className="px-2 py-0.5 bg-emerald-50 text-emerald-700 border border-emerald-200 rounded text-[10px] font-bold">
                        {p.is_verified ? 'CERTIFIED' : 'UNVERIFIED'}
                      </span>
                      <span className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold border ${
                        p.is_demo_data
                          ? 'bg-amber-50 text-amber-800 border-amber-200'
                          : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      }`}>
                        {p.is_demo_data ? 'SAMPLE DATA' : 'LIVE'}
                      </span>
                    </div>
                  </div>

                  {/* Real Double-Entry Stock Ledger */}
                  <div className="space-y-2 bg-slate-50 border border-slate-100 p-2.5 rounded-lg text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-bold uppercase text-slate-500 tracking-wider">Stock Inventory</span>
                      {latestStockUpdate && (
                        <span className="text-[9px] font-mono text-slate-500">
                          {formatDate(latestStockUpdate)}
                        </span>
                      )}
                    </div>

                    {resources.length === 0 ? (
                      <div className="text-[11px] text-slate-500 py-2 text-center">
                        No inventory items recorded for this provider.
                      </div>
                    ) : (
                      resources.map((res) => {
                        const freeQty = Math.max(0, res.available_qty);
                        const totalPool = Math.max(1, res.available_qty + res.reserved_qty + res.delivered_qty);
                        const pct = Math.min(100, Math.round((freeQty / totalPool) * 100));
                        const barColor =
                          res.category === 'FOOD'
                            ? 'bg-amber-500'
                            : res.category === 'WATER'
                            ? 'bg-sky-500'
                            : res.category === 'MEDICINE'
                            ? 'bg-emerald-500'
                            : 'bg-indigo-500';

                        return (
                          <div key={res.id} className="space-y-1">
                            <div className="flex justify-between text-[11px] text-slate-600 gap-2">
                              <span className="truncate" title={res.item_name}>{res.item_name}:</span>
                              <strong className="text-slate-900 font-mono flex-shrink-0">
                                {freeQty.toLocaleString()} {res.unit} free
                              </strong>
                            </div>
                            <div className="w-full bg-slate-200 h-1.5 rounded-full overflow-hidden">
                              <div className={`${barColor} h-full rounded-full transition-all`} style={{ width: `${pct}%` }} />
                            </div>
                            {(res.reserved_qty > 0 || res.delivered_qty > 0) && (
                              <div className="text-[9px] font-mono text-slate-500 flex justify-between">
                                <span>Reserved: {res.reserved_qty.toLocaleString()}</span>
                                <span>Delivered: {res.delivered_qty.toLocaleString()}</span>
                              </div>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>

                <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
                  <span className="text-[11px] text-slate-500 font-semibold">
                    {activeCount} Active Convoy{activeCount !== 1 ? 's' : ''}
                  </span>

                  <button
                    type="button"
                    onClick={() => { setStockError(null); setStockProvider(p); }}
                    className="px-3 py-1.5 border border-slate-300 hover:bg-slate-50 text-slate-700 rounded-lg text-xs font-bold flex items-center gap-1.5 cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add Stock
                  </button>

                  {p.phone ? (
                    <a
                      href={`tel:${p.phone}`}
                      className="px-3 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-sm transition-colors"
                    >
                      <Phone className="w-3 h-3" />
                      <span>Contact</span>
                    </a>
                  ) : (
                    <span className="text-[10px] text-slate-400 font-mono">Phone protected</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        )}
      </section>

      {/* 🚚 SECTION 2: Active Operations & Convoy Tracker */}
      <section className="space-y-3.5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider">
              Active Relief Convoys & Deliveries ({safeAssignments.length})
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Live progression of relief operations from notification to verified field handover.
            </p>
          </div>

          {/* Filter Pills */}
          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-lg border border-slate-200 text-xs self-start sm:self-auto">
            <button
              onClick={() => setActiveTab('ALL')}
              className={`px-3 py-1 rounded-md font-bold transition-colors ${activeTab === 'ALL' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
            >
              All ({safeAssignments.length})
            </button>
            <button
              onClick={() => setActiveTab('ACTIVE')}
              className={`px-3 py-1 rounded-md font-bold transition-colors ${activeTab === 'ACTIVE' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
            >
              Active Operations
            </button>
            <button
              onClick={() => setActiveTab('DELIVERED')}
              className={`px-3 py-1 rounded-md font-bold transition-colors ${activeTab === 'DELIVERED' ? 'bg-white text-emerald-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
            >
              Delivered
            </button>
          </div>
        </div>

        <div className="space-y-4">
          {filteredAssignments.length === 0 ? (
            <div className="p-8 bg-white border border-slate-200 rounded-xl text-center text-xs text-slate-400 space-y-2">
              <Truck className="w-6 h-6 text-slate-300 mx-auto" />
              <div>No operations matching filter.</div>
            </div>
          ) : (
            filteredAssignments.map((asg) => {
              let items: any[] = [];
              try {
                items = JSON.parse(asg.allocated_resources || '[]');
              } catch {}

              return (
                <div 
                  key={asg.id} 
                  className="bg-white border border-slate-200 hover:border-slate-300 rounded-xl p-5 shadow-sm space-y-4 transition-all"
                >
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-slate-100 pb-3.5">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2.5">
                        <span className="font-mono text-xs font-black text-slate-900 bg-slate-100 px-2 py-0.5 rounded">
                          OP #{asg.id}
                        </span>
                        <h3 className="text-sm font-bold text-slate-900">
                          {asg.destination_upazila}, {asg.destination_district}
                        </h3>
                        <StatusBadge status={asg.status} size="sm" />
                      </div>
                      <div className="text-xs text-slate-500 flex flex-wrap items-center gap-x-3">
                        <span>Provider: <strong className="text-slate-800">{asg.provider_name || `Provider #${asg.provider_id}`}</strong></span>
                        <span>•</span>
                        <span>Beneficiary Target: <strong className="text-slate-800">{asg.target_households ? `${asg.target_households} Households` : 'Not specified'}</strong></span>
                        <span>•</span>
                        <span className="text-red-600 font-semibold">Priority: {asg.priority}</span>
                        <span>•</span>
                        <span className="font-mono text-[11px]">{formatDate(asg.created_at)}</span>
                      </div>
                    </div>

                    {/* Action Controls */}
                    <div className="flex items-center gap-2 self-start md:self-center">
                      {asg.status === 'CANCELLED' ? null : asg.status !== 'DELIVERED' ? (
                        <button
                          onClick={() => handleOpenDeliveryModal(asg)}
                          className="px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-sm transition-colors cursor-pointer"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Confirm Ground Delivery</span>
                        </button>
                      ) : (
                        <span className="text-xs text-emerald-700 font-bold flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 rounded-lg border border-emerald-200">
                          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                          <span>Delivered & Verified</span>
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Cargo Manifest Pills */}
                  <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center gap-2 text-xs">
                    <span className="text-[11px] font-bold text-slate-500">Allocated Cargo:</span>
                    {items.map((itm: any, i: number) => (
                      <span key={i} className="px-2.5 py-1 bg-slate-100 border border-slate-200 rounded-md font-mono text-slate-800 font-semibold">
                        {itm.category}: <strong>{itm.quantity} {itm.unit}</strong>
                      </span>
                    ))}
                    {items.length === 0 && (
                      <span className="text-[11px] text-slate-400">
                        No cargo items recorded.
                      </span>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* Modal: Add Relief Provider */}
      <Modal
        isOpen={addProviderOpen}
        onClose={() => setAddProviderOpen(false)}
        title="Register Humanitarian Relief Provider"
        subtitle="Add a certified organization to the deployment roster with live inventory tracking."
      >
        <form onSubmit={handleAddProvider} className="space-y-4">
          <div>
            <label className="block text-slate-700 font-bold text-xs mb-1">Organization Name</label>
            <input
              type="text"
              required
              value={newOrgName}
              onChange={(e) => setNewOrgName(e.target.value)}
              placeholder="e.g. Bangladesh Red Crescent Society - Feni Unit"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900"
            />
          </div>
          <div>
            <label className="block text-slate-700 font-bold text-xs mb-1">Organization Type</label>
            <select
              required
              value={newProviderType}
              onChange={(e) => setNewProviderType(e.target.value as any)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900 bg-white"
            >
              <option value="GOV">Government (GOV)</option>
              <option value="INGO">International NGO (INGO)</option>
              <option value="LOCAL_NGO">Local NGO</option>
              <option value="VOLUNTEER">Volunteer Group</option>
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-700 font-bold text-xs mb-1">Lead Contact Person</label>
              <input
                type="text"
                required
                value={newContactName}
                onChange={(e) => setNewContactName(e.target.value)}
                placeholder="Field Coordinator"
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900"
              />
            </div>
            <div>
              <label className="block text-slate-700 font-bold text-xs mb-1">Phone Number</label>
              <input
                type="text"
                required
                value={newPhone}
                onChange={(e) => setNewPhone(e.target.value)}
                placeholder="+880 1819-000000"
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900 font-mono"
              />
            </div>
          </div>

          {addProviderError && (
            <InlineErrorAlert
              message={addProviderError}
              onRetry={() => void submitAddProvider()}
              disabled={submitting}
            />
          )}

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setAddProviderOpen(false)}
              className="px-3.5 py-2 border border-slate-300 text-slate-600 rounded-lg text-xs font-semibold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold"
            >
              {submitting ? 'Registering...' : 'Register Provider'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal: Add Stock */}
      <Modal
        isOpen={stockProvider !== null}
        onClose={() => setStockProvider(null)}
        title="Add Stock"
        subtitle={`Record supplies held by ${stockProvider?.name ?? 'this provider'}.`}
      >
        <form onSubmit={(e) => { e.preventDefault(); void submitAddStock(); }} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <label className="block text-slate-700 font-bold text-xs">
              Category
              <select
                value={stockCategory}
                onChange={(e) => setStockCategory(e.target.value as ResourceCategory)}
                className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-xs font-normal text-slate-900 bg-white"
              >
                {['FOOD', 'WATER', 'MEDICINE', 'HYGIENE', 'SHELTER', 'BOAT', 'VOLUNTEER', 'TRANSPORT'].map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </label>
            <label className="block text-slate-700 font-bold text-xs">
              Item Name
              <input
                type="text"
                required
                value={stockItemName}
                onChange={(e) => setStockItemName(e.target.value)}
                placeholder="e.g. Dry Food Packs"
                className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-xs font-normal text-slate-900"
              />
            </label>
            <label className="block text-slate-700 font-bold text-xs">
              Quantity
              <input
                type="number"
                min="1"
                required
                value={stockQuantity}
                onChange={(e) => setStockQuantity(parseInt(e.target.value) || 0)}
                className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-xs font-normal text-slate-900 font-mono"
              />
            </label>
            <label className="block text-slate-700 font-bold text-xs">
              Unit
              <input
                type="text"
                required
                value={stockUnit}
                onChange={(e) => setStockUnit(e.target.value)}
                className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-xs font-normal text-slate-900"
              />
            </label>
          </div>

          {stockError && <InlineErrorAlert message={stockError} />}

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setStockProvider(null)}
              className="px-3.5 py-2 border border-slate-300 text-slate-600 rounded-lg text-xs font-semibold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white rounded-lg text-xs font-bold"
            >
              {submitting ? 'Saving...' : 'Add Stock'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal: Quick Notify Provider */}
      <Modal
        isOpen={dispatchModalOpen}
        onClose={() => setDispatchModalOpen(false)}
        title="Notify Humanitarian Relief Provider"
        subtitle="Match certified cargo supplies to a verified flood area."
      >
        <form onSubmit={handleCreateDispatch} className="space-y-4">
          <div>
            <label className="block text-slate-700 font-bold text-xs mb-1">Target Institution / Destination</label>
            <select
              value={targetInstitutionId}
              onChange={(e) => setTargetInstitutionId(parseInt(e.target.value, 10))}
              disabled={institutions.length === 0}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900 bg-white"
            >
              {institutions.length > 0 ? (
                institutions.map((inst) => (
                  <option key={inst.id} value={inst.id}>
                    {inst.name} — {inst.upazila}, {inst.district} ({inst.division})
                  </option>
                ))
              ) : (
                <option value={0}>No institutions loaded</option>
              )}
            </select>
          </div>

          <div>
            <label className="block text-slate-700 font-bold text-xs mb-1">Select Relief Provider</label>
            <select
              value={selectedProviderId}
              onChange={(e) => setSelectedProviderId(parseInt(e.target.value))}
              disabled={providers.length === 0}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900 bg-white"
            >
              {providers.length > 0 ? (
                providers.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))
              ) : (
                <option value={0}>No providers available</option>
              )}
            </select>
          </div>

          <div className="space-y-2 bg-slate-50 border border-slate-200 p-3 rounded-lg text-xs">
            <div className="font-bold text-slate-800">Cargo Supply Allocation</div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block text-[10px] text-slate-600 mb-0.5">Food Packs</label>
                <input
                  type="number"
                  min="0"
                  max={availableStock(selectedProvider, 'FOOD')}
                  value={Math.min(foodPacks, availableStock(selectedProvider, 'FOOD'))}
                  onChange={(e) => setFoodPacks(Math.max(0, parseInt(e.target.value) || 0))}
                  className="w-full border border-slate-300 rounded px-2 py-1 font-mono text-slate-900 text-xs"
                />
                <div className="text-[10px] text-slate-500 mt-0.5">
                  {availableStock(selectedProvider, 'FOOD').toLocaleString()} available
                </div>
              </div>
              <div>
                <label className="block text-[10px] text-slate-600 mb-0.5">Water (Liters)</label>
                <input
                  type="number"
                  min="0"
                  max={availableStock(selectedProvider, 'WATER')}
                  value={Math.min(waterLiters, availableStock(selectedProvider, 'WATER'))}
                  onChange={(e) => setWaterLiters(Math.max(0, parseInt(e.target.value) || 0))}
                  className="w-full border border-slate-300 rounded px-2 py-1 font-mono text-slate-900 text-xs"
                />
                <div className="text-[10px] text-slate-500 mt-0.5">
                  {availableStock(selectedProvider, 'WATER').toLocaleString()} available
                </div>
              </div>
              <div>
                <label className="block text-[10px] text-slate-600 mb-0.5">Medical Kits</label>
                <input
                  type="number"
                  min="0"
                  max={availableStock(selectedProvider, 'MEDICINE')}
                  value={Math.min(medKits, availableStock(selectedProvider, 'MEDICINE'))}
                  onChange={(e) => setMedKits(Math.max(0, parseInt(e.target.value) || 0))}
                  className="w-full border border-slate-300 rounded px-2 py-1 font-mono text-slate-900 text-xs"
                />
                <div className="text-[10px] text-slate-500 mt-0.5">
                  {availableStock(selectedProvider, 'MEDICINE').toLocaleString()} available
                </div>
              </div>
            </div>
          </div>

          {dispatchError && (
            <InlineErrorAlert
              message={dispatchError}
              onRetry={() => void submitCreateDispatch()}
              disabled={submitting}
            />
          )}

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setDispatchModalOpen(false)}
              className="px-3.5 py-2 border border-slate-300 text-slate-600 rounded-lg text-xs font-semibold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || institutions.length === 0 || allocation.length === 0}
              className="px-4 py-2 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white rounded-lg text-xs font-bold flex items-center gap-1.5 cursor-pointer"
            >
              <Send className="w-3.5 h-3.5 text-sky-400" />
              {submitting ? 'Notifying...' : 'Confirm & Notify'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Modal: Confirm Ground Delivery */}
      <Modal
        isOpen={deliveryModalOpen}
        onClose={() => setDeliveryModalOpen(false)}
        title="Confirm Ground Delivery Proof"
        subtitle={`Verifying field handover for Operation #${selectedAssignment?.id} at ${selectedAssignment?.destination_upazila}`}
      >
        <form onSubmit={handleConfirmDelivery} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-700 font-bold text-xs mb-1">Households Served</label>
              <input
                type="number"
                min="1"
                required
                value={householdsServed}
                onChange={(e) => setHouseholdsServed(parseInt(e.target.value) || 0)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900 font-mono"
              />
            </div>
            <div>
              <label className="block text-slate-700 font-bold text-xs mb-1">People Reached</label>
              <input
                type="number"
                min="1"
                required
                value={peopleServed}
                onChange={(e) => setPeopleServed(parseInt(e.target.value) || 0)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900 font-mono"
              />
            </div>
          </div>

          <div>
            <label className="block text-slate-700 font-bold text-xs mb-1">Distribution Ground Point</label>
            <input
              type="text"
              required
              value={distPoint}
              onChange={(e) => setDistPoint(e.target.value)}
              placeholder="e.g. Sonagazi Government College Ground"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs text-slate-900"
            />
          </div>

          {deliveryError && (
            <InlineErrorAlert
              message={deliveryError}
              onRetry={() => void submitConfirmDelivery()}
              disabled={submitting}
            />
          )}

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setDeliveryModalOpen(false)}
              className="px-3.5 py-2 border border-slate-300 text-slate-600 rounded-lg text-xs font-semibold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold"
            >
              {submitting ? 'Confirming...' : 'Verify Ground Delivery'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
