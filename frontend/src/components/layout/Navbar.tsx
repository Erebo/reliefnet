import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  Search,
  User,
  LogOut,
  ChevronRight,
  Map,
  LayoutDashboard,
  Truck,
  BookOpen,
  Menu,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { apiClient } from '../../api/client';
import { SearchResult } from '../../types';

const SEARCHABLE_ENTITIES: SearchResult[] = [
  // Districts
  { id: 101, title: 'Feni District', bangla_title: 'ফেনী জেলা', type: 'DISTRICT', lat: 22.98, lon: 91.39, subtitle: 'Chittagong Division • Active Flood Basin' },
  { id: 102, title: 'Noakhali District', bangla_title: 'নোয়াখালী জেলা', type: 'DISTRICT', lat: 22.76, lon: 91.22, subtitle: 'Chittagong Division • Coastal Surge' },
  { id: 103, title: 'Sylhet District', bangla_title: 'সিলেট জেলা', type: 'DISTRICT', lat: 25.07, lon: 91.93, subtitle: 'Sylhet Division • Haor Flash Flood' },

  // Upazilas
  { id: 201, title: 'Sonagazi Upazila', bangla_title: 'সোনাগাজী', type: 'UPAZILA', lat: 22.85, lon: 91.39, subtitle: 'Feni District • Coastal Embankment' },
  { id: 202, title: 'Parshuram Upazila', bangla_title: 'পরশুরাম', type: 'UPAZILA', lat: 23.21, lon: 91.44, subtitle: 'Feni District • Muhuri River Breach' },
  { id: 203, title: 'Fulgazi Upazila', bangla_title: 'ফুলগাজী', type: 'UPAZILA', lat: 23.14, lon: 91.43, subtitle: 'Feni District • Spillway Inundation' },
  { id: 204, title: 'Feni Sadar', bangla_title: 'ফেনী সদর', type: 'UPAZILA', lat: 23.01, lon: 91.39, subtitle: 'Feni District • Town Center' },
  { id: 205, title: 'Chhagalnaiya Upazila', bangla_title: 'ছাগলনাইয়া', type: 'UPAZILA', lat: 23.03, lon: 91.51, subtitle: 'Feni District • Border Zone' },
  { id: 206, title: 'Daganbhuiyan Upazila', bangla_title: 'দাগনভূঞা', type: 'UPAZILA', lat: 22.93, lon: 91.30, subtitle: 'Feni District • Choto Feni Basin' },
  { id: 207, title: 'Companiganj Upazila (Noakhali)', bangla_title: 'কোম্পানীগঞ্জ', type: 'UPAZILA', lat: 22.76, lon: 91.25, subtitle: 'Noakhali District • Musapur Basin' },
  { id: 208, title: 'Senbagh Upazila', bangla_title: 'সেনবাগ', type: 'UPAZILA', lat: 22.84, lon: 91.21, subtitle: 'Noakhali District • Backwater Depression' },
  { id: 209, title: 'Begumganj Upazila', bangla_title: 'বেগমগঞ্জ', type: 'UPAZILA', lat: 22.95, lon: 91.10, subtitle: 'Noakhali District • Chowmuhani Hub' },
  { id: 210, title: 'Subarnachar Upazila', bangla_title: 'সুবর্ণচর', type: 'UPAZILA', lat: 22.71, lon: 91.16, subtitle: 'Noakhali District • Tidal Polders' },
  { id: 211, title: 'Gowainghat Upazila', bangla_title: 'গোয়াইনঘাট', type: 'UPAZILA', lat: 25.05, lon: 91.91, subtitle: 'Sylhet District • Haor Basin' },
  { id: 212, title: 'Jaintapur Upazila', bangla_title: 'জৈন্তাপুর', type: 'UPAZILA', lat: 25.08, lon: 92.02, subtitle: 'Sylhet District • Sari River Border' },
  { id: 213, title: 'Companiganj Upazila (Sylhet)', bangla_title: 'কোম্পানীগঞ্জ (সিলেট)', type: 'UPAZILA', lat: 25.08, lon: 91.77, subtitle: 'Sylhet District • Bholaganj Basin' },

  // BANBEIS Institutions & Shelters
  { id: 1, title: 'Sonagazi Govt College', bangla_title: 'সোনাগাজী সরকারি কলেজ', type: 'COLLEGE', lat: 22.8485, lon: 91.3912, subtitle: 'Sonagazi, Feni • Verified Shelter (Capacity: 1,500)' },
  { id: 2, title: 'Mangalkandi High School & Cyclone Shelter', bangla_title: 'মঙ্গলকান্দি উচ্চ বিদ্যালয়', type: 'CYCLONE_SHELTER', lat: 22.8610, lon: 91.3780, subtitle: 'Sonagazi, Feni • Verified Shelter (Capacity: 800)' },
  { id: 3, title: 'Char Chandia High School', bangla_title: 'চর চান্দিয়া উচ্চ বিদ্যালয়', type: 'SCHOOL', lat: 22.8350, lon: 91.4020, subtitle: 'Sonagazi, Feni • Coastal Shelter (Capacity: 600)' },
  { id: 4, title: 'Ahmadpur High School & Cyclone Shelter', bangla_title: 'আহমদপুর উচ্চ বিদ্যালয়', type: 'CYCLONE_SHELTER', lat: 22.8250, lon: 91.3700, subtitle: 'Sonagazi, Feni • Ground Shelter (Capacity: 750)' },
  { id: 5, title: 'BRAC Relief Hub – Sonagazi', bangla_title: 'ব্র্যাক রিলিফ হাব সোনাগাজী', type: 'NGO', lat: 22.8430, lon: 91.3850, subtitle: 'Sonagazi, Feni • Emergency Aid Station' },
  { id: 6, title: 'Parshuram Govt College', bangla_title: 'পরশুরাম সরকারি কলেজ', type: 'COLLEGE', lat: 23.1950, lon: 91.4400, subtitle: 'Parshuram, Feni • Verified Shelter (Capacity: 1,200)' },
  { id: 7, title: 'Fulgazi Govt Pilot High School', bangla_title: 'ফুলগাজী সরকারি পাইলট হাই স্কুল', type: 'SCHOOL', lat: 23.1450, lon: 91.4280, subtitle: 'Fulgazi, Feni • Verified Shelter (Capacity: 850)' },
  { id: 8, title: 'BDRCS Flood Response Camp – Parshuram', bangla_title: 'রেড ক্রিসেন্ট ক্যাম্প পরশুরাম', type: 'NGO', lat: 23.2100, lon: 91.4420, subtitle: 'Parshuram, Feni • Red Crescent Squad' },
  { id: 9, title: 'Parshuram Model High School & Shelter', bangla_title: 'পরশুরাম মডেল উচ্চ বিদ্যালয়', type: 'SCHOOL', lat: 23.2180, lon: 91.4450, subtitle: 'Parshuram, Feni • Verified Shelter (Capacity: 950)' },
  { id: 10, title: 'Companiganj Govt High School', bangla_title: 'কোম্পানীগঞ্জ সরকারি উচ্চ বিদ্যালয়', type: 'SCHOOL', lat: 22.7680, lon: 91.2580, subtitle: 'Companiganj, Noakhali • Verified Shelter (Capacity: 1,100)' },
  { id: 11, title: 'Senbagh Degree College', bangla_title: 'সেনবাগ ডিগ্রি কলেজ', type: 'COLLEGE', lat: 22.8450, lon: 91.2150, subtitle: 'Senbagh, Noakhali • Verified Shelter (Capacity: 1,350)' },
  { id: 12, title: 'BDRCS Noakhali District Unit', bangla_title: 'রেড ক্রিসেন্ট নোয়াখালী', type: 'NGO', lat: 22.8100, lon: 91.2200, subtitle: 'Senbagh, Noakhali • NGO Headquarters' },
  { id: 15, title: 'Munshirhat Ali Azam High School & College', bangla_title: 'মুন্সীরহাট আলী আজম উচ্চ বিদ্যালয়', type: 'COLLEGE', lat: 23.0450, lon: 91.4320, subtitle: 'Fulgazi, Feni • Verified Shelter (Capacity: 1,100)' },
  { id: 20, title: 'Gowainghat Govt High School', bangla_title: 'গোয়াইনঘাট সরকারি উচ্চ বিদ্যালয়', type: 'SCHOOL', lat: 25.0550, lon: 91.9100, subtitle: 'Gowainghat, Sylhet • Haor Shelter (Capacity: 1,000)' },
  { id: 21, title: 'Jaintapur Degree College', bangla_title: 'জৈন্তাপুর ডিগ্রি কলেজ', type: 'COLLEGE', lat: 25.0800, lon: 92.0250, subtitle: 'Jaintapur, Sylhet • Border Shelter (Capacity: 750)' },
  { id: 22, title: 'BDRCS Sylhet Haor Response Unit', bangla_title: 'রেড ক্রিসেন্ট সিলেট হাওর', type: 'NGO', lat: 25.0350, lon: 91.8900, subtitle: 'Gowainghat, Sylhet • Haor Boat Base' },
  { id: 23, title: 'Companiganj Thana Sadar High School', bangla_title: 'কোম্পানীগঞ্জ থানা সদর উচ্চ বিদ্যালয়', type: 'SCHOOL', lat: 25.0850, lon: 91.7750, subtitle: 'Companiganj, Sylhet • Verified Shelter (Capacity: 1,300)' },
  { id: 24, title: 'BRAC Sylhet Haor Flood Response Hub', bangla_title: 'ব্র্যাক সিলেট হাওর কেন্দ্র', type: 'NGO', lat: 25.0200, lon: 91.9300, subtitle: 'Gowainghat, Sylhet • Relief Depot' },
  { id: 35, title: 'Feni Government College & Shelter', bangla_title: 'ফেনী সরকারি কলেজ', type: 'COLLEGE', lat: 23.0080, lon: 91.4050, subtitle: 'Feni Sadar • Verified Shelter (Capacity: 2,500)' },
  { id: 36, title: 'Feni Central High School Relief Camp', bangla_title: 'ফেনী সেন্ট্রাল হাই স্কুল', type: 'SCHOOL', lat: 22.9850, lon: 91.4250, subtitle: 'Feni Sadar • Town Camp (Capacity: 1,200)' },
];

const NAV_ITEMS = [
  { label: 'Overview', path: '/overview', icon: LayoutDashboard },
  { label: 'Response Map', path: '/map', icon: Map },
  { label: 'Relief Operations', path: '/operations', icon: Truck },
  { label: 'About', path: '/about', icon: BookOpen },
];

export const Navbar: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const searchDebounceRef = useRef<number | null>(null);

  // Close mobile menu and search dropdown on route change or Escape
  useEffect(() => {
    setMobileMenuOpen(false);
    setIsSearchOpen(false);
  }, [location.pathname, location.search]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMobileMenuOpen(false);
        setIsSearchOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const filterLocal = (q: string): SearchResult[] => {
    const term = q.trim().toLowerCase();
    if (!term) return [];
    return SEARCHABLE_ENTITIES.filter(
      (e) =>
        e.title.toLowerCase().includes(term) ||
        (e.bangla_title && e.bangla_title.includes(term)) ||
        (e.subtitle && e.subtitle.toLowerCase().includes(term)) ||
        e.type.toLowerCase().includes(term)
    );
  };

  const runSearch = async (searchText: string) => {
    const trimmed = searchText.trim();
    if (!trimmed) {
      setResults([]);
      setIsSearchOpen(false);
      return;
    }

    const localMatches = filterLocal(trimmed);
    setResults(localMatches);
    setIsSearchOpen(localMatches.length > 0);

    try {
      const res = await apiClient.get<SearchResult[]>(`/geo/search?q=${encodeURIComponent(trimmed)}`);
      if (Array.isArray(res.data) && res.data.length > 0) {
        setResults(res.data);
        setIsSearchOpen(true);
      }
    } catch {
      // Keep local fallback matches if API lookup fails
    }
  };

  const handleQueryChange = (val: string) => {
    setQuery(val);
    if (searchDebounceRef.current) {
      window.clearTimeout(searchDebounceRef.current);
    }
    if (!val.trim()) {
      setResults([]);
      setIsSearchOpen(false);
      return;
    }
    const local = filterLocal(val);
    setResults(local);
    setIsSearchOpen(local.length > 0);

    searchDebounceRef.current = window.setTimeout(() => {
      void runSearch(val);
    }, 200);
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void runSearch(query);
  };

  const handleSelectResult = (result: SearchResult) => {
    setIsSearchOpen(false);
    setMobileMenuOpen(false);
    setQuery('');
    navigate(
      `/map?lat=${result.lat}&lon=${result.lon}&zoom=14&title=${encodeURIComponent(result.title)}&type=${result.type}`
    );
  };

  const isNavActive = (path: string) =>
    location.pathname === path ||
    (path === '/overview' && (location.pathname === '/' || location.pathname.startsWith('/reports/')));

  return (
    <header className="bg-white border-b border-slate-200 z-40 sticky top-0">
      <div className="h-16 max-w-7xl mx-auto px-4 md:px-6 flex items-center justify-between gap-3 lg:gap-6">
        {/* Brand + Desktop Primary Navigation (never clipped on 1280px) */}
        <div className="flex items-center gap-4 lg:gap-6 flex-shrink-0">
          <button
            type="button"
            onClick={() => navigate('/overview')}
            className="flex items-center gap-2.5 text-left rounded-lg py-1 pr-1 hover:opacity-90 transition-opacity flex-shrink-0"
          >
            <span className="w-8 h-8 rounded-lg bg-slate-900 text-white font-semibold text-xs flex items-center justify-center flex-shrink-0 font-mono">
              RN
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-semibold tracking-tight text-slate-900 leading-none whitespace-nowrap">
                ReliefNet
              </span>
              <span className="block md:hidden xl:block text-xs text-slate-600 mt-1 leading-none whitespace-nowrap">
                Bangladesh Flood Operations
              </span>
            </span>
          </button>

          <nav aria-label="Primary" className="hidden md:flex items-center gap-1 pl-3 lg:pl-6 border-l border-slate-200 flex-shrink-0">
            {NAV_ITEMS.map((item) => {
              const active = isNavActive(item.path);
              return (
                <button
                  key={item.path}
                  type="button"
                  onClick={() => navigate(item.path)}
                  aria-current={active ? 'page' : undefined}
                  className={`px-2.5 xl:px-3 py-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 xl:gap-2 transition-colors whitespace-nowrap flex-shrink-0 ${
                    active
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                  }`}
                >
                  <item.icon className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Desktop Search + Operator Controls */}
        <div className="flex items-center gap-2 lg:gap-3 min-w-0 flex-1 justify-end">
          {/* Desktop Search */}
          <div className="relative hidden md:block flex-1 max-w-xs min-w-0">
            <form onSubmit={handleSearchSubmit}>
              <div className="relative">
                <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" aria-hidden="true" />
                <input
                  type="search"
                  aria-label="Search district, upazila, or shelter"
                  placeholder="Search district, upazila, shelter…"
                  value={query}
                  onChange={(e) => handleQueryChange(e.target.value)}
                  onFocus={() => {
                    if (query.trim().length > 0 && results.length > 0) {
                      setIsSearchOpen(true);
                    }
                  }}
                  className="w-full h-10 bg-slate-50 border border-slate-200 rounded-lg pl-9 pr-3 text-xs text-slate-900 placeholder-slate-500 focus:bg-white focus:border-slate-400 transition-colors"
                />
              </div>
            </form>

            {isSearchOpen && results.length > 0 && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setIsSearchOpen(false)} aria-hidden="true" />
                <div
                  role="listbox"
                  aria-label="Location search results"
                  className="absolute top-full left-0 right-0 mt-2 bg-white border border-slate-200 rounded-lg shadow-lg overflow-hidden z-50 max-h-72 overflow-y-auto divide-y divide-slate-100"
                >
                  {results.map((r) => (
                    <button
                      key={`${r.type}-${r.id}`}
                      type="button"
                      onClick={() => handleSelectResult(r)}
                      className="w-full text-left p-3 hover:bg-slate-50 flex items-center justify-between gap-2 text-xs transition-colors"
                    >
                      <div className="min-w-0">
                        <div className="font-semibold text-slate-900 flex items-center gap-2 flex-wrap">
                          <span className="truncate">{r.title}</span>
                          <span className="text-xs px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 uppercase font-mono">
                            {r.type}
                          </span>
                        </div>
                        {r.subtitle && <div className="text-xs text-slate-600 mt-0.5 truncate">{r.subtitle}</div>}
                      </div>
                      <ChevronRight className="w-4 h-4 text-slate-400 flex-shrink-0" aria-hidden="true" />
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>

          {/* User Controls (Desktop) */}
          <div className="hidden md:flex items-center gap-3 flex-shrink-0">
            {user ? (
              <>
                <div className="hidden lg:block text-right leading-tight max-w-[150px]">
                  <div className="text-xs font-semibold text-slate-900 truncate">{user.full_name}</div>
                  <div className="text-xs text-slate-600 font-mono uppercase">{user.role}</div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    logout();
                    navigate('/login');
                  }}
                  aria-label="Sign Out"
                  title="Sign Out"
                  className="h-10 px-3 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 hover:text-slate-900 text-xs font-semibold inline-flex items-center gap-1.5 transition-colors whitespace-nowrap flex-shrink-0"
                >
                  <LogOut className="w-4 h-4" aria-hidden="true" />
                  <span className="hidden lg:inline">Sign Out</span>
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => navigate('/login')}
                className="h-10 inline-flex items-center gap-1.5 px-4 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-colors"
              >
                <User className="w-4 h-4" aria-hidden="true" />
                <span>Sign In</span>
              </button>
            )}
          </div>

          {/* Mobile Menu Toggle Button (< md) */}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-nav-drawer"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            className="md:hidden w-10 h-10 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 flex items-center justify-center transition-colors"
          >
            {mobileMenuOpen ? <X className="w-5 h-5" aria-hidden="true" /> : <Menu className="w-5 h-5" aria-hidden="true" />}
          </button>
        </div>
      </div>

      {/* Mobile Collapsible Menu Drawer */}
      {mobileMenuOpen && (
        <div
          id="mobile-nav-drawer"
          className="md:hidden border-t border-slate-200 bg-white px-4 py-4 space-y-4 shadow-lg"
        >
          {/* Full-width Mobile Search */}
          <div className="relative">
            <form onSubmit={handleSearchSubmit}>
              <div className="relative">
                <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" aria-hidden="true" />
                <input
                  type="search"
                  aria-label="Search district, upazila, or shelter"
                  placeholder="Search district, upazila, shelter…"
                  value={query}
                  onChange={(e) => handleQueryChange(e.target.value)}
                  className="w-full h-11 bg-slate-50 border border-slate-200 rounded-lg pl-9 pr-3 text-sm text-slate-900 placeholder-slate-500 focus:bg-white focus:border-slate-400"
                />
              </div>
            </form>

            {isSearchOpen && results.length > 0 && (
              <div className="mt-2 bg-white border border-slate-200 rounded-lg shadow-sm divide-y divide-slate-100 max-h-56 overflow-y-auto">
                {results.map((r) => (
                  <button
                    key={`mobile-${r.type}-${r.id}`}
                    type="button"
                    onClick={() => handleSelectResult(r)}
                    className="w-full text-left p-3 hover:bg-slate-50 flex items-center justify-between gap-2 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-900 truncate">{r.title}</div>
                      {r.subtitle && <div className="text-xs text-slate-600 truncate">{r.subtitle}</div>}
                    </div>
                    <ChevronRight className="w-4 h-4 text-slate-400 flex-shrink-0" aria-hidden="true" />
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Mobile Primary Navigation Links */}
          <nav aria-label="Mobile Navigation" className="grid grid-cols-1 gap-1">
            {NAV_ITEMS.map((item) => {
              const active = isNavActive(item.path);
              return (
                <button
                  key={`mobile-nav-${item.path}`}
                  type="button"
                  onClick={() => {
                    navigate(item.path);
                    setMobileMenuOpen(false);
                  }}
                  aria-current={active ? 'page' : undefined}
                  className={`w-full min-h-[44px] px-3 py-2.5 rounded-lg text-sm font-semibold flex items-center gap-3 transition-colors text-left ${
                    active
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  <item.icon className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Mobile Account Footer */}
          <div className="pt-3 border-t border-slate-200 flex items-center justify-between gap-3">
            {user ? (
              <>
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-slate-900 truncate">{user.full_name}</div>
                  <div className="text-xs text-slate-600 font-mono uppercase">{user.role}</div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    logout();
                    navigate('/login');
                  }}
                  className="min-h-[44px] px-4 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold inline-flex items-center gap-2 flex-shrink-0"
                >
                  <LogOut className="w-4 h-4" aria-hidden="true" />
                  <span>Sign Out</span>
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  navigate('/login');
                }}
                className="w-full min-h-[44px] rounded-lg bg-slate-900 text-white text-sm font-semibold flex items-center justify-center gap-2"
              >
                <User className="w-4 h-4" aria-hidden="true" />
                <span>Sign In</span>
              </button>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
