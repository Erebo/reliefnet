import React, { useEffect, useRef, useState } from 'react';
import maplibregl, { Map as MapLibreInstance, Marker, NavigationControl } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import {
  Phone,
  CheckCircle2,
  Truck,
  ArrowLeft,
  X,
  ChevronDown,
  ShieldCheck,
  Package,
  Crosshair,
  ChevronRight,
  AlertTriangle,
  Send,
} from 'lucide-react';
import { Institution, FloodSimulation, ReliefAssignment, ReliefProvider } from '../../types';
import { apiClient } from '../../api/client';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { InlineErrorAlert } from '../../components/ui/InlineErrorAlert';
import { formatDate, getApiErrorMessage } from '../../lib/utils';
import { useScenario } from '../../context/ScenarioContext';
import { useMapState } from '../../context/MapStateContext';
import { feniSarData, noakhaliSarData, sylhetSarData } from './sarFloodData';

interface MapProps {
  initialLat?: number;
  initialLon?: number;
  initialZoom?: number;
  initialScenario?: string;
  initialInstId?: number;
  initialArea?: string;
}

function calculateDistance(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) *
      Math.sin(dLon / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return parseFloat((R * c).toFixed(1));
}

// ─── Flood Scenario Definitions ──────────────────────────────────────────────
const FLOOD_SCENARIOS = [
  {
    id: 'feni',
    name: 'Feni & Muhuri River Flood',
    division: 'Chittagong',
    district: 'Feni',
    severity: 'CRITICAL',
    severityColor: 'bg-red-600',
    water_depth: '1.8 – 3.2 m',
    affected_population: 185000,
    affected_upazilas: ['Sonagazi', 'Feni Sadar', 'Parshuram', 'Fulgazi', 'Daganbhuiyan', 'Chhagalnaiya'],
    center: { lat: 22.98, lon: 91.39, zoom: 10.0 },
    polygon: feniSarData.polygon,
    sar_metadata: feniSarData.sarMetadata,
    institutions: [
      // ─── Sector A: Parshuram & Fulgazi North (Northern Basin) ─────────────────────
      { id: 6, name: 'Parshuram Govt College', bangla_name: 'পরশুরাম সরকারি কলেজ', type: 'COLLEGE', district: 'Feni', upazila: 'Parshuram', union: 'Parshuram Sadar', latitude: 23.1950, longitude: 91.4400, capacity_est: 1200, phone: '+880 1812-234567', email: 'principal@parshuramcollege.edu.bd', address: 'College Road, Parshuram, Feni' },
      { id: 9, name: 'Parshuram Model High School & Shelter', bangla_name: 'পরশুরাম মডেল উচ্চ বিদ্যালয় ও আশ্রয়কেন্দ্র', type: 'SCHOOL', district: 'Feni', upazila: 'Parshuram', union: 'Parshuram Sadar', latitude: 23.2180, longitude: 91.4450, capacity_est: 950, phone: '+880 1812-987654', email: 'parshuram.model@gmail.com', address: 'Station Road, Parshuram, Feni' },
      { id: 7, name: 'Fulgazi Govt Pilot High School', bangla_name: 'ফুলগাজী সরকারি পাইলট হাই স্কুল', type: 'SCHOOL', district: 'Feni', upazila: 'Fulgazi', union: 'Fulgazi Sadar', latitude: 23.1450, longitude: 91.4280, capacity_est: 850, phone: '+880 1815-345678', email: 'head@fulgazipilot.edu.bd', address: 'Fulgazi Sadar, Feni' },

      // ─── Sector B: Feni Sadar & Fulgazi Spillway (Mid Basin) ──────────────────────
      { id: 35, name: 'Feni Government College & Shelter', bangla_name: 'ফেনী সরকারি কলেজ ও আশ্রয়কেন্দ্র', type: 'COLLEGE', district: 'Feni', upazila: 'Feni Sadar', union: 'Feni Pourashava', latitude: 23.0080, longitude: 91.4050, capacity_est: 2500, phone: '+880 1819-110022', email: 'fenigovtcollege@gmail.com', address: 'College Road, Feni Sadar' },
      { id: 36, name: 'Feni Central High School Relief Camp', bangla_name: 'ফেনী সেন্ট্রাল হাই স্কুল ত্রাণ কেন্দ্র', type: 'SCHOOL', district: 'Feni', upazila: 'Feni Sadar', union: 'Feni Pourashava', latitude: 22.9850, longitude: 91.4250, capacity_est: 1200, phone: '+880 1712-001122', email: 'fenicentral@gmail.com', address: 'Trunk Road, Feni Sadar' },
      { id: 15, name: 'Munshirhat Ali Azam High School & College', bangla_name: 'মুন্সীরহাট আলী আজম উচ্চ বিদ্যালয় ও কলেজ', type: 'COLLEGE', district: 'Feni', upazila: 'Fulgazi', union: 'Munshirhat', latitude: 23.0450, longitude: 91.4320, capacity_est: 1100, phone: '+880 1815-778899', email: 'munshirhat.college@gmail.com', address: 'Munshirhat Bazar, Fulgazi, Feni' },
      { id: 16, name: "Fulgazi Women's College & Shelter", bangla_name: 'ফুলগাজী মহিলা কলেজ ও বন্যা আশ্রয়কেন্দ্র', type: 'COLLEGE', district: 'Feni', upazila: 'Fulgazi', union: 'Fulgazi Sadar', latitude: 23.0650, longitude: 91.4280, capacity_est: 800, phone: '+880 1815-443322', email: 'fulgazi.womens@gmail.com', address: 'Hospital Road, Fulgazi, Feni' },

      // ─── Sector C: Sonagazi & Muhuri Basin (Evenly Spaced Across North, South, East, West) ─
      { id: 2, name: 'Mangalkandi High School & Cyclone Shelter', bangla_name: 'মঙ্গলকান্দি উচ্চ বিদ্যালয়', type: 'CYCLONE_SHELTER', district: 'Feni', upazila: 'Sonagazi', union: 'Mangalkandi', latitude: 22.8750, longitude: 91.3720, capacity_est: 1500, phone: '+880 1817-678901', email: 'mangalkandi.school@gmail.com', address: 'Mangalkandi Union, Sonagazi, Feni' },
      { id: 37, name: 'Ahmadpur High School & Emergency Camp', bangla_name: 'আহমদপুর উচ্চ বিদ্যালয় ও ত্রাণ ক্যাম্প', type: 'SCHOOL', district: 'Feni', upazila: 'Sonagazi', union: 'Char Majlishpur', latitude: 22.8820, longitude: 91.3950, capacity_est: 950, phone: '+880 1833-445566', email: 'ahmadpur.school@gmail.com', address: 'Ahmadpur, Sonagazi, Feni' },
      { id: 1, name: 'Sonagazi Government College', bangla_name: 'সোনাগাজী সরকারি কলেজ', type: 'COLLEGE', district: 'Feni', upazila: 'Sonagazi', union: 'Sonagazi Sadar', latitude: 22.8485, longitude: 91.3912, capacity_est: 1200, phone: '+880 1819-345678', email: 'principal@sonagazigovtcollege.edu.bd', address: 'College Road, Sonagazi, Feni' },
      { id: 3, name: 'Sonagazi Model High School', bangla_name: 'সোনাগাজী মডেল হাই স্কুল', type: 'SCHOOL', district: 'Feni', upazila: 'Sonagazi', union: 'Sonagazi Sadar', latitude: 22.8550, longitude: 91.3650, capacity_est: 850, phone: '+880 1818-567890', email: 'headmaster@sonagazimodel.edu.bd', address: 'Station Road, Sonagazi' },
      { id: 4, name: 'BDRCS Sonagazi Disaster Response Unit', bangla_name: 'বাংলাদেশ রেড ক্রিসেন্ট - সোনাগাজী', type: 'NGO', district: 'Feni', upazila: 'Sonagazi', union: 'Sonagazi Sadar', latitude: 22.8320, longitude: 91.4050, capacity_est: 600, phone: '+880 1819-876543', email: 'sonagazi@bdrcs.org', address: 'Red Crescent Disaster Response Unit, Sonagazi' },
      { id: 38, name: 'Char Chandia High School & Cyclone Shelter', bangla_name: 'চর চান্দিয়া উচ্চ বিদ্যালয় ও সাইক্লোন আশ্রয়কেন্দ্র', type: 'CYCLONE_SHELTER', district: 'Feni', upazila: 'Sonagazi', union: 'Char Chandia', latitude: 22.8050, longitude: 91.3750, capacity_est: 1400, phone: '+880 1911-889900', email: 'charchandia.school@gmail.com', address: 'Char Chandia Coastal Belt, Sonagazi, Feni' },
      { id: 39, name: 'Muhuri River Regulator Emergency Camp', bangla_name: 'মুহুরী রেগুলেটর জরুরি উদ্ধার ক্যাম্প', type: 'NGO', district: 'Feni', upazila: 'Sonagazi', union: 'Char Chandia', latitude: 22.8420, longitude: 91.4350, capacity_est: 700, phone: '+880 1819-556688', email: 'muhuri.regulator@gmail.com', address: 'Muhuri Regulator Dam, Sonagazi, Feni' },
      { id: 40, name: 'Char Dorbesh Union Cyclone Shelter', bangla_name: 'চর দরবেশ ইউনিয়ন ঘূর্ণিঝড় আশ্রয়কেন্দ্র', type: 'CYCLONE_SHELTER', district: 'Feni', upazila: 'Sonagazi', union: 'Char Dorbesh', latitude: 22.8150, longitude: 91.4200, capacity_est: 1300, phone: '+880 1817-223344', email: 'chardorbesh.cs@gmail.com', address: 'Char Dorbesh, Sonagazi, Feni' },

      // ─── Sector D: Daganbhuiyan Lowlands (Western Sector) ─────────────────────────
      { id: 17, name: 'Daganbhuiyan Ataturk Govt Model High School', bangla_name: 'দাগনভূঞা আতাতুর্ক সরকারি মডেল হাই স্কুল', type: 'SCHOOL', district: 'Feni', upazila: 'Daganbhuiyan', union: 'Daganbhuiyan Sadar', latitude: 22.9450, longitude: 91.3420, capacity_est: 1100, phone: '+880 1818-223344', email: 'ataturk.model@gmail.com', address: 'Ataturk Road, Daganbhuiyan, Feni' },
      { id: 18, name: 'Iqbal Memorial College & Flood Shelter', bangla_name: 'ইকবাল মেমোরিয়াল কলেজ ও বন্যা আশ্রয়কেন্দ্র', type: 'COLLEGE', district: 'Feni', upazila: 'Daganbhuiyan', union: 'Daganbhuiyan Sadar', latitude: 22.9180, longitude: 91.3520, capacity_est: 900, phone: '+880 1818-556677', email: 'iqbal.college@gmail.com', address: 'Hospital Road, Daganbhuiyan, Feni' },

      // ─── Sector E: Chhagalnaiya Agricultural Depression (Eastern Sector) ──────────
      { id: 19, name: 'Chhagalnaiya Govt Pilot High School', bangla_name: 'ছাগলনাইয়া সরকারি পাইলট উচ্চ বিদ্যালয়', type: 'SCHOOL', district: 'Feni', upazila: 'Chhagalnaiya', union: 'Chhagalnaiya Sadar', latitude: 23.0320, longitude: 91.4980, capacity_est: 1000, phone: '+880 1814-112233', email: 'chhagalnaiya.pilot@gmail.com', address: 'College Road, Chhagalnaiya, Feni' },
      { id: 25, name: "Chhagalnaiya Women's College & Shelter", bangla_name: 'ছাগলনাইয়া মহিলা কলেজ ও আশ্রয়কেন্দ্র', type: 'COLLEGE', district: 'Feni', upazila: 'Chhagalnaiya', union: 'Chhagalnaiya Sadar', latitude: 23.0080, longitude: 91.5050, capacity_est: 850, phone: '+880 1814-445566', email: 'chhagalnaiya.womens@gmail.com', address: 'Pourashava Road, Chhagalnaiya, Feni' },
    ],
  },
  {
    id: 'noakhali',
    name: 'Meghna Coastal Surge – Noakhali',
    division: 'Chittagong',
    district: 'Noakhali',
    severity: 'SEVERE',
    severityColor: 'bg-orange-600',
    water_depth: '1.2 – 2.0 m',
    affected_population: 94000,
    affected_upazilas: ['Companiganj', 'Senbagh', 'Subarnachar', 'Kabirhat'],
    center: { lat: 22.76, lon: 91.22, zoom: 10.5 },
    polygon: noakhaliSarData.polygon,
    sar_metadata: noakhaliSarData.sarMetadata,
    institutions: [
      // Sector A: Companiganj Musapur Regulator Breach & Lower Meghna Inundation (Bottom-Right Sector)
      { id: 10, name: 'Companiganj Govt High School', bangla_name: 'কোম্পানীগঞ্জ সরকারি উচ্চ বিদ্যালয়', type: 'SCHOOL', district: 'Noakhali', upazila: 'Companiganj', union: 'Basurhat Pourashava', latitude: 22.7680, longitude: 91.2580, capacity_est: 1100, phone: '+880 1810-112233', email: 'head@companiganjhs.edu.bd', address: 'Basurhat Town, Companiganj, Noakhali' },
      { id: 12, name: 'BDRCS Noakhali District Unit', bangla_name: 'বাংলাদেশ রেড ক্রিসেন্ট - নোয়াখালী', type: 'NGO', district: 'Noakhali', upazila: 'Companiganj', union: 'Companiganj Sadar', latitude: 22.7550, longitude: 91.2750, capacity_est: 600, phone: '+880 1819-778899', email: 'noakhali@bdrcs.org', address: 'BDRCS Field Hub, Companiganj, Noakhali' },
      { id: 26, name: 'Musapur Union High School & Cyclone Shelter', bangla_name: 'মুছাপুর ইউনিয়ন উচ্চ বিদ্যালয় ও সাইক্লোন শেল্টার', type: 'CYCLONE_SHELTER', district: 'Noakhali', upazila: 'Companiganj', union: 'Musapur', latitude: 22.7350, longitude: 91.2850, capacity_est: 1600, phone: '+880 1810-334455', email: 'musapur.school@gmail.com', address: 'Musapur Regulator Road, Companiganj, Noakhali' },
      { id: 27, name: 'Char Elahi Cyclone Shelter & Primary School', bangla_name: 'চর এলাহী আশ্রয়কেন্দ্র ও সরকারি প্রাথমিক বিদ্যালয়', type: 'CYCLONE_SHELTER', district: 'Noakhali', upazila: 'Companiganj', union: 'Char Elahi', latitude: 22.7050, longitude: 91.2950, capacity_est: 1200, phone: '+880 1810-556677', email: 'charelahi.school@gmail.com', address: 'Char Elahi Coastal Belt, Companiganj, Noakhali' },

      // Sector B: Subarnachar Tidal Surge & Polder Wetlands (Bottom-Left Sector)
      { id: 13, name: 'Subarnachar Shahid Zainal Abedin Model High School', bangla_name: 'সুবর্ণচর শহীদ জয়নাল আবেদীন মডেল উচ্চ বিদ্যালয়', type: 'SCHOOL', district: 'Noakhali', upazila: 'Subarnachar', union: 'Char Jabbar', latitude: 22.7120, longitude: 91.1650, capacity_est: 1400, phone: '+880 1812-998877', email: 'subarnachar.school@gmail.com', address: 'Char Jabbar Bazar, Subarnachar, Noakhali' },
      { id: 28, name: 'Char Jabbar Degree College & Coastal Shelter', bangla_name: 'চর জব্বার ডিগ্রি কলেজ ও ঘূর্ণিঝড় আশ্রয়কেন্দ্র', type: 'CYCLONE_SHELTER', district: 'Noakhali', upazila: 'Subarnachar', union: 'Char Jabbar', latitude: 22.6820, longitude: 91.1550, capacity_est: 1100, phone: '+880 1812-445566', email: 'charjabbar.college@gmail.com', address: 'Coastal Embankment Road, Subarnachar, Noakhali' },

      // Sector C: Kabirhat & Senbagh Backwater Depression (Top Sector)
      { id: 11, name: 'Senbagh Degree College', bangla_name: 'সেনবাগ ডিগ্রি কলেজ', type: 'COLLEGE', district: 'Noakhali', upazila: 'Senbagh', union: 'Senbagh Sadar', latitude: 22.8450, longitude: 91.2150, capacity_est: 800, phone: '+880 1811-445566', email: 'principal@senbaghcollege.edu.bd', address: 'Senbagh, Noakhali' },
      { id: 14, name: 'BRAC Noakhali Coastal Response Hub', bangla_name: 'ব্র্যাক নোয়াখালী উপকূলীয় কেন্দ্র', type: 'NGO', district: 'Noakhali', upazila: 'Kabirhat', union: 'Kabirhat Sadar', latitude: 22.8350, longitude: 91.1900, capacity_est: 450, phone: '+880 1713-667788', email: 'noakhali@brac.net', address: 'Kabirhat Road, Noakhali' },
      { id: 29, name: 'Kabirhat Govt Model High School', bangla_name: 'কবিরহাট সরকারি মডেল উচ্চ বিদ্যালয়', type: 'SCHOOL', district: 'Noakhali', upazila: 'Kabirhat', union: 'Kabirhat Sadar', latitude: 22.8520, longitude: 91.1980, capacity_est: 1250, phone: '+880 1811-223344', email: 'kabirhat.model@gmail.com', address: 'Kabirhat Town, Noakhali' },
    ],
  },
  {
    id: 'sylhet',
    name: 'Sylhet Surma River Flash Flood',
    division: 'Sylhet',
    district: 'Sylhet',
    severity: 'HIGH',
    severityColor: 'bg-amber-500',
    water_depth: '2.5 – 4.0 m',
    affected_population: 210000,
    affected_upazilas: ['Gowainghat', 'Companiganj', 'Jaintapur'],
    center: { lat: 25.07, lon: 91.93, zoom: 10.5 },
    polygon: sylhetSarData.polygon,
    sar_metadata: sylhetSarData.sarMetadata,
    institutions: [
      // Sector A: Surma River Channel & Gowainghat Haor Basin (Center Sector)
      { id: 20, name: 'Gowainghat Govt High School', bangla_name: 'গোয়াইনঘাট সরকারি উচ্চ বিদ্যালয়', type: 'SCHOOL', district: 'Sylhet', upazila: 'Gowainghat', union: 'Gowainghat Sadar', latitude: 25.0550, longitude: 91.9100, capacity_est: 1000, phone: '+880 1815-112233', email: 'head@gowainghaths.edu.bd', address: 'Gowainghat Sadar, Sylhet' },
      { id: 22, name: 'BDRCS Sylhet Haor Response Unit', bangla_name: 'বাংলাদেশ রেড ক্রিসেন্ট - সিলেট হাওর', type: 'NGO', district: 'Sylhet', upazila: 'Gowainghat', union: 'Gowainghat Sadar', latitude: 25.0350, longitude: 91.8900, capacity_est: 500, phone: '+880 1819-334455', email: 'sylhet.haor@bdrcs.org', address: 'BDRCS Haor Unit, Gowainghat, Sylhet' },
      { id: 24, name: 'BRAC Sylhet Haor Flood Response Hub', bangla_name: 'ব্র্যাক সিলেট হাওর বন্যা কেন্দ্র', type: 'NGO', district: 'Sylhet', upazila: 'Gowainghat', union: 'Gowainghat Sadar', latitude: 25.0200, longitude: 91.9300, capacity_est: 380, phone: '+880 1713-889900', email: 'sylhet.haor@brac.net', address: 'BRAC Haor Centre, Gowainghat, Sylhet' },
      { id: 30, name: 'Alirgaon High School & Haor Shelter', bangla_name: 'আলিঁরগাঁও উচ্চ বিদ্যালয় ও আশ্রয়কেন্দ্র', type: 'SCHOOL', district: 'Sylhet', upazila: 'Gowainghat', union: 'Alirgaon', latitude: 25.0600, longitude: 91.9550, capacity_est: 850, phone: '+880 1815-667788', email: 'alirgaon.school@gmail.com', address: 'Alirgaon Bazar, Gowainghat, Sylhet' },

      // Sector B: Companiganj Bholaganj Wetlands (Western / Left Sector)
      { id: 23, name: 'Companiganj Thana Sadar High School', bangla_name: 'কোম্পানীগঞ্জ থানা সদর উচ্চ বিদ্যালয়', type: 'SCHOOL', district: 'Sylhet', upazila: 'Companiganj', union: 'Companiganj Sadar', latitude: 25.0850, longitude: 91.7750, capacity_est: 1300, phone: '+880 1812-556677', email: 'companiganj.sylhet@gmail.com', address: 'Thana Road, Companiganj, Sylhet' },
      { id: 31, name: 'Bholaganj Border Primary Shelter School', bangla_name: 'ভোলাগঞ্জ সীমান্ত প্রাথমিক বিদ্যালয় ও আশ্রয়কেন্দ্র', type: 'SCHOOL', district: 'Sylhet', upazila: 'Companiganj', union: 'Bholaganj', latitude: 25.1100, longitude: 91.7700, capacity_est: 800, phone: '+880 1812-778899', email: 'bholaganj.school@gmail.com', address: 'Bholaganj Zero Point Road, Companiganj, Sylhet' },
      { id: 32, name: 'BRAC Companiganj Flood Rescue Station', bangla_name: 'ব্র্যাক কোম্পানীগঞ্জ বন্যা উদ্ধার কেন্দ্র', type: 'NGO', district: 'Sylhet', upazila: 'Companiganj', union: 'Companiganj Sadar', latitude: 25.0700, longitude: 91.8050, capacity_est: 500, phone: '+880 1713-776655', email: 'companiganj.brac@gmail.com', address: 'BRAC Complex, Companiganj, Sylhet' },

      // Sector C: Jaintapur Border Haors & Sari River Overflow (Eastern / Right Sector)
      { id: 21, name: 'Jaintapur Degree College', bangla_name: 'জৈন্তাপুর ডিগ্রি কলেজ', type: 'COLLEGE', district: 'Sylhet', upazila: 'Jaintapur', union: 'Jaintapur Sadar', latitude: 25.0800, longitude: 92.0250, capacity_est: 750, phone: '+880 1816-445566', email: 'principal@jaintapurcollege.edu.bd', address: 'Jaintapur Sadar, Sylhet' },
      { id: 33, name: 'Jaintapur Govt High School', bangla_name: 'জৈন্তাপুর সরকারি উচ্চ বিদ্যালয়', type: 'SCHOOL', district: 'Sylhet', upazila: 'Jaintapur', union: 'Jaintapur Sadar', latitude: 25.0650, longitude: 92.0450, capacity_est: 1050, phone: '+880 1816-778899', email: 'jaintapur.govt@gmail.com', address: 'Main Road, Jaintapur, Sylhet' },
      { id: 34, name: 'Sari River Haor Rescue Camp', bangla_name: 'সারি নদী হাওর উদ্ধার ক্যাম্প', type: 'NGO', district: 'Sylhet', upazila: 'Jaintapur', union: 'Nijpat', latitude: 25.0950, longitude: 92.0500, capacity_est: 600, phone: '+880 1819-223344', email: 'sari.rescue@gmail.com', address: 'Sari Ghat, Jaintapur, Sylhet' },
    ],
  },
];

type PanelMode = 'AREA_OVERVIEW' | 'INSTITUTION_DETAILS' | 'VERIFY_FORM' | 'ASSIGN_RELIEF' | 'TRACK_OPERATION';

export const MapLibreMap: React.FC<MapProps> = ({
  initialLat,
  initialLon,
  initialZoom,
  initialScenario,
  initialInstId,
  initialArea,
}) => {
  const { activeScenarioId, setActiveScenarioId } = useScenario();
  const {
    mapViewState,
    setMapViewState,
    panelMode,
    setPanelMode,
    selectedInst,
    setSelectedInst,
    targetedPlaceName,
    setTargetedPlaceName,
    isOverlayOpen,
    setIsOverlayOpen,
    activeAssignment,
    setActiveAssignment,
    verifyCondition,
    setVerifyCondition,
    verifyNeeds,
    setVerifyNeeds,
    verifyPeople,
    setVerifyPeople,
    verifyChildren,
    setVerifyChildren,
    verifyNotes,
    setVerifyNotes,
    selectedProviderId,
    setSelectedProviderId,
    foodQuantity,
    setFoodQuantity,
    waterQuantity,
    setWaterQuantity,
    medQuantity,
    setMedQuantity,
  } = useMapState();

  const mapContainer = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreInstance | null>(null);
  const markersRef = useRef<Marker[]>([]);
  const areaMarkerRef = useRef<Marker | null>(null);
  const targetMarkerRef = useRef<Marker | null>(null);
  const styleInitializedRef = useRef(false);

  const [showScenarioPicker, setShowScenarioPicker] = useState(false);

  const activeScenario = FLOOD_SCENARIOS.find(s => s.id === activeScenarioId) || FLOOD_SCENARIOS[0];

  // Real institutions from backend for active scenario (fallback list used only until API responds)
  const [institutions, setInstitutions] = useState<Institution[]>([]);
  const [institutionsError, setInstitutionsError] = useState<string | null>(null);
  const [providers, setProviders] = useState<ReliefProvider[]>([]);
  const [providersError, setProvidersError] = useState<string | null>(null);

  const [submittingVerify, setSubmittingVerify] = useState(false);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [submittingAssign, setSubmittingAssign] = useState(false);
  const [assignError, setAssignError] = useState<string | null>(null);
  const [submittingDelivery, setSubmittingDelivery] = useState(false);
  const [deliveryError, setDeliveryError] = useState<string | null>(null);
  const [isMapLoaded, setIsMapLoaded] = useState(false);
  const [isRadarMode, setIsRadarMode] = useState(false);

  const MAP_ASSIGNMENT_STORAGE_KEY = 'reliefnet_map_assignment_id';

  // Dynamic radar mode layer styling
  useEffect(() => {
    if (!map.current || !isMapLoaded) return;
    try {
      if (map.current.getLayer('flood-zones-fill')) {
        map.current.setPaintProperty(
          'flood-zones-fill',
          'fill-color',
          isRadarMode ? '#0284c7' : '#ef4444'
        );
        map.current.setPaintProperty(
          'flood-zones-fill',
          'fill-opacity',
          isRadarMode ? 0.45 : 0.32
        );
      }
      if (map.current.getLayer('flood-zones-line')) {
        map.current.setPaintProperty(
          'flood-zones-line',
          'line-color',
          isRadarMode ? '#38bdf8' : '#dc2626'
        );
        map.current.setPaintProperty(
          'flood-zones-line',
          'line-width',
          isRadarMode ? 2.5 : 3
        );
      }
    } catch (e) {
      console.warn('Could not update map paint properties', e);
    }
  }, [isRadarMode, isMapLoaded]);

  // Sync initial props from URL navigation
  useEffect(() => {
    if (initialScenario && initialScenario !== activeScenarioId) {
      const scenario = FLOOD_SCENARIOS.find(s => s.id === initialScenario);
      if (scenario) {
        setActiveScenarioId(initialScenario);
        if (map.current && isMapLoaded) {
          renderScenarioPolygon(scenario, map.current);
        }
      }
    }
  }, [initialScenario, isMapLoaded]);

  useEffect(() => {
    if (map.current && isMapLoaded) {
      const scenario = FLOOD_SCENARIOS.find(s => s.id === activeScenarioId) || FLOOD_SCENARIOS[0];
      renderScenarioPolygon(scenario, map.current);
    }
  }, [activeScenarioId, isMapLoaded]);

  const loadInstitutions = async (districtName: string) => {
    setInstitutionsError(null);
    try {
      const res = await apiClient.get<Institution[]>('/institutions', {
        params: { district: districtName, limit: 200 },
      });
      if (Array.isArray(res.data)) {
        setInstitutions(res.data);
      } else {
        throw new Error('Unexpected response from institutions service');
      }
    } catch (err) {
      setInstitutionsError(getApiErrorMessage(err, 'Failed to load verification institutions.'));
    }
  };

  useEffect(() => {
    const targetScenarioId = initialScenario || activeScenarioId;
    const scenario = FLOOD_SCENARIOS.find(s => s.id === targetScenarioId) || FLOOD_SCENARIOS[0];
    void loadInstitutions(scenario.district);
  }, [activeScenarioId, initialScenario]);

  useEffect(() => {
    const targetScenarioId = initialScenario || activeScenarioId;
    const targetScenario = FLOOD_SCENARIOS.find(s => s.id === targetScenarioId) || FLOOD_SCENARIOS[0];

    if (initialLat !== undefined && initialLon !== undefined && !initialInstId) {
      setSelectedInst(null);
      if (initialArea) setTargetedPlaceName(initialArea);
      if (map.current && isMapLoaded) {
        map.current.flyTo({
          center: [initialLon, initialLat],
          zoom: initialZoom || 14.5,
          duration: 1200,
          essential: true,
        });
      }
      return;
    }

    if (!initialInstId || institutions.length === 0) return;
    if (institutions[0].district.toLowerCase() !== targetScenario.district.toLowerCase()) return;

    const byId = institutions.find(i => i.id === initialInstId);
    const byArea = initialArea
      ? institutions.find(i =>
          initialArea.toLowerCase().includes(i.upazila.toLowerCase()) ||
          (i.union && initialArea.toLowerCase().includes(i.union.toLowerCase())) ||
          i.name.toLowerCase().includes(initialArea.toLowerCase())
        )
      : undefined;
    const target = byId || byArea;
    if (target) {
      setSelectedInst(target);
      setPanelMode('INSTITUTION_DETAILS');
      setIsOverlayOpen(true);
      if (initialArea) setTargetedPlaceName(initialArea);
      if (map.current && isMapLoaded) {
        map.current.flyTo({
          center: [target.longitude, target.latitude],
          zoom: initialZoom || 14.5,
          duration: 1200,
          essential: true,
        });
      }
    }
  }, [initialInstId, initialArea, initialLat, initialLon, initialZoom, initialScenario, activeScenarioId, institutions, isMapLoaded]);

  // Load providers from API
  const loadProviders = async () => {
    setProvidersError(null);
    try {
      const res = await apiClient.get<ReliefProvider[]>('/providers');
      if (Array.isArray(res.data)) {
        setProviders(res.data);
        if (res.data.length > 0 && !res.data.some(p => p.id === selectedProviderId)) {
          setSelectedProviderId(res.data[0].id);
        }
      }
    } catch (err) {
      setProvidersError(getApiErrorMessage(err, 'Failed to load relief providers.'));
    }
  };

  useEffect(() => {
    void loadProviders();
  }, []);

  // Rehydrate an active assignment created from /map across page reloads from the real backend
  useEffect(() => {
    const savedId = sessionStorage.getItem(MAP_ASSIGNMENT_STORAGE_KEY);
    if (!savedId || activeAssignment) return;
    const parsedId = parseInt(savedId, 10);
    if (Number.isNaN(parsedId)) {
      sessionStorage.removeItem(MAP_ASSIGNMENT_STORAGE_KEY);
      return;
    }
    apiClient
      .get<ReliefAssignment>(`/assignments/${parsedId}`)
      .then((res) => {
        if (res.data && typeof res.data === 'object' && 'id' in res.data) {
          setActiveAssignment(res.data);
          setPanelMode('TRACK_OPERATION');
          setIsOverlayOpen(true);
        }
      })
      .catch(() => {
        sessionStorage.removeItem(MAP_ASSIGNMENT_STORAGE_KEY);
      });
  }, []);

  // ─── Switch scenario ────────────────────────────────────────────────────────
  const handleSelectScenario = (scenarioId: string) => {
    const scenario = FLOOD_SCENARIOS.find(s => s.id === scenarioId);
    if (!scenario || !map.current) return;

    sessionStorage.removeItem(MAP_ASSIGNMENT_STORAGE_KEY);
    setActiveAssignment(null);
    setActiveScenarioId(scenarioId);
    setShowScenarioPicker(false);
    setSelectedInst(null);
    setTargetedPlaceName(undefined);
    setVerifyError(null);
    setAssignError(null);
    setDeliveryError(null);
    setPanelMode('AREA_OVERVIEW');
    setIsOverlayOpen(true);
    setMapViewState({
      lat: scenario.center.lat,
      lon: scenario.center.lon,
      zoom: scenario.center.zoom,
    });

    // Fly to the new area
    map.current.flyTo({
      center: [scenario.center.lon, scenario.center.lat],
      zoom: scenario.center.zoom,
      essential: true,
      duration: 1800,
    });

    // Re-render flood polygon
    renderScenarioPolygon(scenario, map.current);
  };

  const renderScenarioPolygon = (scenario: typeof FLOOD_SCENARIOS[0], mapInstance: MapLibreInstance) => {
    const geojsonData: any = {
      type: 'FeatureCollection',
      features: [scenario.polygon],
    };

    if (mapInstance.getSource('flood-zones')) {
      (mapInstance.getSource('flood-zones') as maplibregl.GeoJSONSource).setData(geojsonData);
    }
  };

  // ─── Initialize map ─────────────────────────────────────────────────────────
  useEffect(() => {
    if (!mapContainer.current) return;

    const initialScenarioObj =
      FLOOD_SCENARIOS.find(s => s.id === (initialScenario || activeScenarioId)) || activeScenario;
    const hasUrlTarget = initialLat !== undefined && initialLon !== undefined;
    // Start slightly wider when arriving via an Overview/search transition so flyTo visibly animates in
    const startLat = hasUrlTarget
      ? initialScenarioObj.center.lat
      : mapViewState
      ? mapViewState.lat
      : initialScenarioObj.center.lat;
    const startLon = hasUrlTarget
      ? initialScenarioObj.center.lon
      : mapViewState
      ? mapViewState.lon
      : initialScenarioObj.center.lon;
    const startZoom = hasUrlTarget
      ? Math.min(initialScenarioObj.center.zoom + 0.5, 11.2)
      : mapViewState
      ? mapViewState.zoom
      : initialScenarioObj.center.zoom;

    styleInitializedRef.current = false;

    const mapInstance = new maplibregl.Map({
      container: mapContainer.current,
      style: {
        version: 8,
        sources: {
          'osm-tiles': {
            type: 'raster',
            tiles: [
              'https://a.tile.openstreetmap.org/{z}/{x}/{y}.png',
              'https://b.tile.openstreetmap.org/{z}/{x}/{y}.png',
              'https://c.tile.openstreetmap.org/{z}/{x}/{y}.png',
            ],
            tileSize: 256,
            attribution: '© OpenStreetMap contributors',
          },
        },
        layers: [{ id: 'osm-layer', type: 'raster', source: 'osm-tiles', minzoom: 0, maxzoom: 19 }],
      },
      center: [startLon, startLat],
      zoom: startZoom,
      minZoom: 4.5,
      maxZoom: 18,
      renderWorldCopies: false,
      attributionControl: false,
    });

    mapInstance.addControl(new NavigationControl({ showCompass: false }), 'bottom-left');

    const initializeStyleAndLayers = () => {
      if (styleInitializedRef.current) return;
      styleInitializedRef.current = true;
      map.current = mapInstance;

      if (!mapInstance.getSource('flood-zones')) {
        mapInstance.addSource('flood-zones', {
          type: 'geojson',
          data: { type: 'FeatureCollection', features: [initialScenarioObj.polygon] },
        });
      }

      if (!mapInstance.getLayer('flood-zones-fill')) {
        mapInstance.addLayer({
          id: 'flood-zones-fill',
          type: 'fill',
          source: 'flood-zones',
          paint: { 'fill-color': '#ef4444', 'fill-opacity': 0.32 },
        });
      }

      if (!mapInstance.getLayer('flood-zones-line')) {
        mapInstance.addLayer({
          id: 'flood-zones-line',
          type: 'line',
          source: 'flood-zones',
          paint: { 'line-color': '#dc2626', 'line-width': 3 },
        });
      }

      setIsMapLoaded(true);

      mapInstance.on('moveend', () => {
        const center = mapInstance.getCenter();
        setMapViewState({
          lat: center.lat,
          lon: center.lng,
          zoom: mapInstance.getZoom(),
        });
      });

      if (initialLat !== undefined && initialLon !== undefined) {
        mapInstance.flyTo({
          center: [initialLon, initialLat],
          zoom: initialZoom || 14.5,
          duration: 1200,
          essential: true,
        });
      }

      mapInstance.on('click', 'flood-zones-fill', () => {
        setSelectedInst(null);
        setPanelMode('AREA_OVERVIEW');
        setIsOverlayOpen(true);
      });

      mapInstance.on('mouseenter', 'flood-zones-fill', () => {
        mapInstance.getCanvas().style.cursor = 'pointer';
      });
      mapInstance.on('mouseleave', 'flood-zones-fill', () => {
        mapInstance.getCanvas().style.cursor = '';
      });
    };

    // style.load fires immediately once style JSON parses (without waiting for all external OSM PNG tiles)
    mapInstance.on('style.load', initializeStyleAndLayers);
    mapInstance.on('load', initializeStyleAndLayers);
    if (mapInstance.isStyleLoaded()) {
      initializeStyleAndLayers();
    }

    return () => {
      styleInitializedRef.current = false;
      setIsMapLoaded(false);
      map.current = null;
      mapInstance.remove();
    };
  }, []);

  // ─── Render markers when scenario or selection changes ──────────────────────
  useEffect(() => {
    if (!map.current || !isMapLoaded) return;

    // Clear old markers
    markersRef.current.forEach(m => m.remove());
    markersRef.current = [];
    if (areaMarkerRef.current) { areaMarkerRef.current.remove(); areaMarkerRef.current = null; }
    if (targetMarkerRef.current) { targetMarkerRef.current.remove(); targetMarkerRef.current = null; }

    const scenario = FLOOD_SCENARIOS.find(s => s.id === activeScenarioId) || FLOOD_SCENARIOS[0];

    // 🔴 Red area badge pin at center (absolute positioning so it stays fixed to coordinates)
    const redPin = document.createElement('div');
    redPin.className = 'absolute top-0 left-0 cursor-pointer flex flex-col items-center select-none z-10 group';
    redPin.innerHTML = `
      <div class="px-3 py-1.5 bg-red-600 border-2 border-white text-white rounded-lg text-xs font-black tracking-wide shadow-2xl flex items-center gap-2 group-hover:scale-110 group-hover:bg-red-700 transition-all">
        <span class="relative flex h-3 w-3">
          <span class="radar-ping-wave animate-ping absolute inline-flex h-full w-full rounded-full bg-white opacity-75"></span>
          <span class="relative inline-flex rounded-full h-3 w-3 bg-white"></span>
        </span>
        <span>AFFECTED AREA — ${scenario.district}</span>
      </div>
      <div class="w-3 h-3 bg-red-600 rotate-45 -mt-1.5 border-r-2 border-b-2 border-white"></div>
    `;
    redPin.addEventListener('click', () => {
      setSelectedInst(null);
      setPanelMode('AREA_OVERVIEW');
      setIsOverlayOpen(true);
    });

    areaMarkerRef.current = new maplibregl.Marker({ element: redPin, anchor: 'bottom', subpixelPositioning: true })
      .setLngLat([scenario.center.lon, scenario.center.lat])
      .addTo(map.current!);

    // 🟢 Green dots for each institution + 🚨 BLINKING RED EMERGENCY LIGHT on Targeted Location
    institutions.forEach(inst => {
      const el = document.createElement('div');
      const isSelected = selectedInst?.id === inst.id;
      el.className = 'absolute top-0 left-0 cursor-pointer group flex items-center justify-center p-3 z-10';
      
      if (isSelected) {
        el.innerHTML = `
          <div class="relative flex items-center justify-center">
            <!-- Blinking Red Pulse Waves (Radar Range) -->
            <div class="radar-ping-wave absolute w-28 h-28 rounded-full bg-red-600/35 pointer-events-none"></div>
            <div class="marker-urgent absolute w-16 h-16 rounded-full bg-red-600/55 pointer-events-none"></div>
            
            <!-- Floating Pointing Beacon Banner -->
            <div class="absolute -top-14 left-1/2 -translate-x-1/2 bg-red-600 border-2 border-white text-white text-xs font-black px-3.5 py-1.5 rounded-full shadow-2xl flex items-center gap-2 whitespace-nowrap animate-bounce z-20">
              <span class="relative flex h-2.5 w-2.5">
                <span class="radar-ping-wave animate-ping absolute inline-flex h-full w-full rounded-full bg-white opacity-90"></span>
                <span class="relative inline-flex rounded-full h-2.5 w-2.5 bg-white"></span>
              </span>
              <span>${targetedPlaceName || inst.union || inst.upazila || inst.name}</span>
            </div>

            <!-- Blinking Red Light Strobe Core -->
            <div class="marker-urgent relative w-8 h-8 rounded-full bg-red-600 border-2 border-white shadow-2xl flex items-center justify-center ring-4 ring-red-500 animate-pulse z-10">
              <div class="radar-ping-wave w-3 h-3 rounded-full bg-white animate-ping"></div>
            </div>
          </div>
        `;
      } else {
        el.innerHTML = `
          <div class="relative w-5 h-5 rounded-full bg-emerald-500 border-2 border-white shadow-xl group-hover:scale-150 group-hover:bg-emerald-600 transition-all flex items-center justify-center">
            <div class="w-1.5 h-1.5 rounded-full bg-white"></div>
          </div>
          <div class="absolute bottom-full mb-2 hidden group-hover:block bg-slate-900 text-white text-xs font-semibold px-2.5 py-1 rounded shadow-2xl whitespace-nowrap z-20 pointer-events-none">
            ${inst.name}
          </div>
        `;
      }

      el.addEventListener('click', (e) => {
        e.stopPropagation();
        setSelectedInst(inst);
        setTargetedPlaceName(inst.union || inst.upazila || inst.name);
        setPanelMode('INSTITUTION_DETAILS');
        setIsOverlayOpen(true);
        map.current?.flyTo({ center: [inst.longitude, inst.latitude], zoom: 14.5, essential: true });
      });

      const marker = new maplibregl.Marker({ element: el, anchor: 'center', subpixelPositioning: true })
        .setLngLat([inst.longitude, inst.latitude])
        .addTo(map.current!);
      markersRef.current.push(marker);
    });

    // Fallback animated red beacon if navigated directly to coordinates with no selected institution
    if (!selectedInst && initialLat !== undefined && initialLon !== undefined) {
      const targetEl = document.createElement('div');
      targetEl.className = 'absolute top-0 left-0 flex items-center justify-center p-3 z-10';
      targetEl.innerHTML = `
        <div class="relative flex items-center justify-center">
          <div class="radar-ping-wave absolute w-28 h-28 rounded-full bg-red-600/35 pointer-events-none"></div>
          <div class="marker-urgent absolute w-16 h-16 rounded-full bg-red-600/55 pointer-events-none"></div>
          <div class="absolute -top-14 left-1/2 -translate-x-1/2 bg-red-600 border-2 border-white text-white text-xs font-black px-3.5 py-1.5 rounded-full shadow-2xl flex items-center gap-2 whitespace-nowrap animate-bounce z-20">
            <span class="relative flex h-2.5 w-2.5">
              <span class="radar-ping-wave animate-ping absolute inline-flex h-full w-full rounded-full bg-white opacity-90"></span>
              <span class="relative inline-flex rounded-full h-2.5 w-2.5 bg-white"></span>
            </span>
            <span>${targetedPlaceName || initialArea || scenario.district}</span>
          </div>
          <div class="marker-urgent relative w-8 h-8 rounded-full bg-red-600 border-2 border-white shadow-2xl flex items-center justify-center ring-4 ring-red-500 animate-pulse z-10">
            <div class="radar-ping-wave w-3 h-3 rounded-full bg-white animate-ping"></div>
          </div>
        </div>
      `;
      targetMarkerRef.current = new maplibregl.Marker({ element: targetEl, anchor: 'center', subpixelPositioning: true })
        .setLngLat([initialLon, initialLat])
        .addTo(map.current!);
    }
  }, [isMapLoaded, institutions, selectedInst, activeScenarioId, targetedPlaceName, initialLat, initialLon, initialArea]);

  // Submit Verification
  const submitVerification = async () => {
    if (!selectedInst) return;
    setSubmittingVerify(true);
    setVerifyError(null);
    try {
      await apiClient.post('/verification', {
        institution_id: selectedInst.id,
        reported_condition: verifyCondition,
        status: 'VERIFIED',
        notes: verifyNotes,
      });
      const updated = { ...selectedInst, verification_status: 'VERIFIED' as const };
      setSelectedInst(updated);
      setInstitutions(prev => prev.map(i => (i.id === updated.id ? updated : i)));
      setAssignError(null);
      setPanelMode('ASSIGN_RELIEF');
    } catch (err) {
      setVerifyError(getApiErrorMessage(err, 'Failed to submit ground verification.'));
    } finally {
      setSubmittingVerify(false);
    }
  };

  const handleConfirmVerification = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitVerification();
  };

  // Submit Relief Assignment
  const submitAssignRelief = async () => {
    if (!selectedInst) {
      setAssignError('Please select a verified institution before assigning relief.');
      return;
    }
    setSubmittingAssign(true);
    setAssignError(null);
    const totalPeople = verifyPeople + verifyChildren;
    const estHouseholds = Math.max(1, Math.round(totalPeople / 4));

    const destinationDivision = selectedInst.division || activeScenario.division;
    const destinationDistrict = selectedInst.district || activeScenario.district;
    const destinationUpazila = selectedInst.upazila || activeScenario.affected_upazilas[0];

    try {
      const res = await apiClient.post<ReliefAssignment>('/assignments', {
        provider_id: selectedProviderId,
        destination_division: destinationDivision,
        destination_district: destinationDistrict,
        destination_upazila: destinationUpazila,
        destination_union: selectedInst.union || undefined,
        destination_locality: targetedPlaceName || selectedInst.name,
        destination_lat: selectedInst.latitude,
        destination_lon: selectedInst.longitude,
        target_households: estHouseholds,
        target_people: totalPeople,
        priority: 'HIGH',
        allocated_resources: JSON.stringify([
          { category: 'FOOD', item_name: 'Emergency Food Packs', quantity: foodQuantity, unit: 'packages' },
          { category: 'WATER', item_name: 'Clean Drinking Water', quantity: waterQuantity, unit: 'liters' },
          { category: 'MEDICINE', item_name: 'First Aid Kits', quantity: medQuantity, unit: 'kits' },
        ]),
        notes: `Dispatched for verified anchor: ${selectedInst.name}`,
      });

      if (!res.data || typeof res.data !== 'object' || !('id' in res.data)) {
        throw new Error('Unexpected response from assignment service.');
      }

      sessionStorage.setItem(MAP_ASSIGNMENT_STORAGE_KEY, String(res.data.id));
      setDeliveryError(null);
      setActiveAssignment(res.data);
      setPanelMode('TRACK_OPERATION');
    } catch (err) {
      setAssignError(getApiErrorMessage(err, 'Failed to create relief assignment.'));
    } finally {
      setSubmittingAssign(false);
    }
  };

  const handleAssignRelief = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitAssignRelief();
  };

  const handleAdvanceStatus = async (newStatus: any) => {
    if (!activeAssignment) return;
    setDeliveryError(null);
    try {
      const res = await apiClient.patch<ReliefAssignment>(`/assignments/${activeAssignment.id}/status`, { status: newStatus });
      setActiveAssignment(res.data);
    } catch (err) {
      setDeliveryError(getApiErrorMessage(err, 'Failed to update assignment status.'));
    }
  };

  const handleCompleteDelivery = async () => {
    if (!activeAssignment) return;
    setSubmittingDelivery(true);
    setDeliveryError(null);
    const totalPeople = activeAssignment.target_people || (verifyPeople + verifyChildren);
    const estHouseholds = activeAssignment.target_households || Math.max(1, Math.round(totalPeople / 4));
    try {
      const res = await apiClient.post('/deliveries', {
        assignment_id: activeAssignment.id,
        people_served: totalPeople,
        households_served: estHouseholds,
        distribution_point:
          selectedInst?.name ||
          activeAssignment.destination_locality ||
          `${activeAssignment.destination_upazila} Distribution Centre`,
        status: 'DELIVERED',
        items: [
          { resource_category: 'FOOD', item_name: 'Food Packs', quantity_delivered: foodQuantity, unit: 'packages' },
          { resource_category: 'WATER', item_name: 'Water', quantity_delivered: waterQuantity, unit: 'liters' },
          { resource_category: 'MEDICINE', item_name: 'Med Kits', quantity_delivered: medQuantity, unit: 'kits' },
        ],
      });
      setActiveAssignment({
        ...activeAssignment,
        status: res.data?.status || 'DELIVERED',
      });
    } catch (err) {
      setDeliveryError(getApiErrorMessage(err, 'Failed to confirm ground delivery.'));
    } finally {
      setSubmittingDelivery(false);
    }
  };

  const nearbyPoints = institutions
    .map(inst => ({
      ...inst,
      distance: calculateDistance(activeScenario.center.lat, activeScenario.center.lon, inst.latitude, inst.longitude),
    }))
    .sort((a, b) => a.distance - b.distance);

  const severityBadge: Record<string, string> = {
    CRITICAL: 'bg-red-100 text-red-800 border-red-300',
    SEVERE: 'bg-orange-100 text-orange-800 border-orange-300',
    HIGH: 'bg-amber-100 text-amber-800 border-amber-300',
  };

  return (
    <div className="relative w-full h-[calc(100vh-4rem)] min-h-[500px] overflow-hidden">
      {/* Map Canvas */}
      <div ref={mapContainer} className="w-full h-full bg-slate-100" style={{ width: '100%', height: '100%' }} />

      {/* ─── TOP HUD WRAPPER (Prevents overlaps across Scenario, SMS Banner, and Command Panel) ─── */}
      <div className="pointer-events-none absolute inset-x-3 sm:inset-x-4 top-3 sm:top-4 z-20 flex flex-col gap-2 md:flex-row md:items-start md:justify-between md:gap-3">
        {/* LEFT COLUMN: Flood Scenario Selector Panel + Controls */}
        <div className="w-full md:w-72 flex-shrink-0 flex flex-col gap-2">
          <div className="flex items-start gap-2 md:block">
            {/* Scenario Selector Panel (Exactly 3 options, no duplicate header) */}
            <div className="pointer-events-auto flex-1 min-w-0 bg-white/95 backdrop-blur border border-slate-200 rounded-xl shadow-lg overflow-hidden">
          {showScenarioPicker ? (
            <div>
              <div className="px-3.5 py-2.5 bg-slate-100/90 border-b border-slate-200 flex items-center justify-between">
                <span className="text-[10px] font-black uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-red-600 animate-pulse" />
                  Select Scenario (3 Options)
                </span>
                <button
                  onClick={() => setShowScenarioPicker(false)}
                  className="text-slate-400 hover:text-slate-700 p-0.5 rounded transition-colors"
                  title="Collapse picker"
                >
                  <ChevronDown className="w-4 h-4 rotate-180" />
                </button>
              </div>

              <div className="divide-y divide-slate-100">
                {FLOOD_SCENARIOS.map(scenario => {
                  const isSelected = scenario.id === activeScenarioId;
                  return (
                    <button
                      key={scenario.id}
                      onClick={() => handleSelectScenario(scenario.id)}
                      className={`w-full px-3.5 py-2.5 flex items-center gap-2.5 text-left transition-colors ${
                        isSelected ? 'bg-slate-900 text-white' : 'hover:bg-slate-50 text-slate-800'
                      }`}
                    >
                      <span className={`w-2 h-2 rounded-full ${scenario.severityColor} flex-shrink-0`} />
                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-bold truncate">{scenario.name}</div>
                        <div className={`text-[10px] ${isSelected ? 'text-slate-300' : 'text-slate-500'}`}>
                          {scenario.district} • {scenario.severity} • {(scenario.affected_population / 1000).toFixed(0)}K affected
                        </div>
                      </div>
                      {isSelected && (
                        <span className="ml-2 text-emerald-400 text-[10px] font-bold flex-shrink-0 px-2 py-0.5 bg-emerald-950/70 border border-emerald-600/70 rounded">
                          ACTIVE
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            <button
              onClick={() => setShowScenarioPicker(true)}
              className="w-full px-3.5 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 transition-colors"
              title="Click to view all 3 scenarios"
            >
              <div className="flex items-center gap-2.5">
                <span className={`w-2.5 h-2.5 rounded-full ${activeScenario.severityColor} animate-pulse flex-shrink-0`} />
                <div className="text-left">
                  <div className="text-xs font-black text-slate-900 leading-tight">{activeScenario.name}</div>
                  <div className="text-[10px] text-slate-500 mt-0.5">{activeScenario.district} • {activeScenario.water_depth} depth</div>
                </div>
              </div>
              <ChevronDown className="w-4 h-4 text-slate-500 flex-shrink-0" />
            </button>
          )}
        </div>

            {/* Mobile-only Command Panel Toggle (prevents button overlapping scenario or banner on <768px) */}
            <button
              type="button"
              onClick={() => setIsOverlayOpen(!isOverlayOpen)}
              className="pointer-events-auto md:hidden min-h-[44px] px-3 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold rounded-xl shadow-lg flex items-center gap-1.5 flex-shrink-0 transition-colors"
            >
              <AlertTriangle className="w-3.5 h-3.5 text-red-400" />
              <span>{isOverlayOpen ? 'Hide Panel' : 'Panel'}</span>
            </button>
          </div>

        {/* Go to Affected Area + Legend */}
        <div className="pointer-events-auto bg-white/95 backdrop-blur border border-slate-200 rounded-xl shadow-md p-3 space-y-2.5">
          <button
            onClick={() => {
              map.current?.flyTo({
                center: [activeScenario.center.lon, activeScenario.center.lat],
                zoom: activeScenario.center.zoom,
                essential: true,
              });
              setSelectedInst(null);
              setPanelMode('AREA_OVERVIEW');
              setIsOverlayOpen(true);
            }}
            className="w-full py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 shadow-sm transition-colors"
          >
            <Crosshair className="w-3.5 h-3.5" />
            <span>Go to Affected Area</span>
          </button>

          <div className="flex items-center gap-4 text-[11px] text-slate-600 font-medium">
            <span className="flex items-center gap-1.5">
              <span className={`w-3 h-3 rounded-sm ${isRadarMode ? 'bg-sky-500/40 border-2 border-sky-400' : 'bg-red-500/40 border-2 border-red-600'} inline-block`} />
              <span className={isRadarMode ? 'text-sky-700 font-bold' : 'text-red-700 font-bold'}>
                {isRadarMode ? 'SAR Radar Mask' : 'Flood Zone'}
              </span>
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-full bg-emerald-500 border-2 border-white shadow-sm inline-block" />
              <span className="text-emerald-700 font-bold">Verify Point</span>
            </span>
          </div>

          {/* Sentinel-1 SAR Radar Mode Switcher */}
          <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
            <button
              onClick={() => setIsRadarMode(!isRadarMode)}
              className={`px-2 py-1 rounded text-[10px] font-bold flex items-center gap-1.5 transition-all border ${
                isRadarMode
                  ? 'bg-sky-950 text-sky-300 border-sky-700 shadow-sm ring-1 ring-sky-500/30'
                  : 'bg-slate-50 hover:bg-slate-100 text-slate-700 border-slate-200'
              }`}
            >
              <span className={`w-2 h-2 rounded-full ${isRadarMode ? 'bg-sky-400 animate-pulse' : 'bg-slate-400'}`} />
              <span>{isRadarMode ? 'SAR Radar: ON' : 'View SAR Radar Mask'}</span>
            </button>
            <span className="text-[10px] text-slate-500 font-mono flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
              Sentinel-1 (10m)
            </span>
          </div>
        </div>
      </div>

      {/* ─── CENTER COLUMN: Active Targeted Verification Point Banner ─── */}
      <div className="w-full md:flex-1 md:min-w-0 md:flex md:justify-center pointer-events-none">
        {selectedInst && (
          <div className="pointer-events-auto w-full md:max-w-md bg-slate-900/95 backdrop-blur-md text-white border-2 border-red-500/80 px-3.5 py-2.5 rounded-2xl shadow-2xl flex items-center justify-between gap-3 animate-in fade-in slide-in-from-top-2">
            <div className="flex items-center gap-3 min-w-0">
              <span className="relative flex h-3 w-3 flex-shrink-0">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3 w-3 bg-red-500"></span>
              </span>
              <div className="text-xs text-left min-w-0">
                <span className="text-[10px] text-red-400 font-bold uppercase tracking-wider block truncate">Pointed From SMS Distress Signal</span>
                <div className="flex items-center gap-1.5 mt-0.5 flex-wrap">
                  <span className="font-black text-sm text-white truncate">{targetedPlaceName || selectedInst.union || selectedInst.upazila}</span>
                  <span className="text-slate-400 text-xs font-medium">({selectedInst.district})</span>
                </div>
                <span className="text-[11px] text-emerald-400 block mt-0.5 font-medium truncate">
                  Centre: <strong className="text-emerald-300 font-bold">{selectedInst.name}</strong>
                </span>
              </div>
            </div>
            <button
              onClick={() => {
                map.current?.flyTo({ center: [selectedInst.longitude, selectedInst.latitude], zoom: 15, essential: true });
              }}
              className="px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white rounded-xl text-[11px] font-bold flex items-center gap-1 transition-colors cursor-pointer flex-shrink-0 shadow-sm"
            >
              <Crosshair className="w-3.5 h-3.5" /> Focus Pin
            </button>
          </div>
        )}
      </div>

      {/* ─── RIGHT COLUMN: Floating Verification & Command Tab ─── */}
      <div className={`w-full flex-shrink-0 flex justify-end pointer-events-none ${isOverlayOpen ? 'md:w-[22rem]' : 'md:w-auto'}`}>
      {isOverlayOpen && (
        <div className="pointer-events-auto w-full md:w-[22rem] max-h-[38vh] md:max-h-[calc(100vh-5.5rem)] bg-white border border-slate-200 shadow-2xl rounded-xl overflow-hidden flex flex-col">
          {/* Header */}
          <div className="px-4 py-3 bg-slate-900 text-white flex items-center justify-between flex-shrink-0">
            <div className="flex items-center gap-2 min-w-0">
              {panelMode !== 'AREA_OVERVIEW' && (
                <button
                  onClick={() => {
                    if (panelMode === 'VERIFY_FORM') setPanelMode('INSTITUTION_DETAILS');
                    else if (panelMode === 'INSTITUTION_DETAILS') { setSelectedInst(null); setPanelMode('AREA_OVERVIEW'); }
                    else setPanelMode('AREA_OVERVIEW');
                  }}
                  className="p-1 hover:bg-slate-800 rounded text-slate-300 flex-shrink-0"
                >
                  <ArrowLeft className="w-4 h-4" />
                </button>
              )}
              <div className="min-w-0">
                <div className="text-xs font-bold text-white flex items-center gap-1.5">
                  {panelMode === 'AREA_OVERVIEW' && <><span className="w-2 h-2 rounded-full bg-amber-400" /><span>Flood Scenario Overview</span></>}
                  {panelMode === 'INSTITUTION_DETAILS' && <><span className="w-2 h-2 rounded-full bg-emerald-400" /><span>Contact & Verify</span></>}
                  {panelMode === 'VERIFY_FORM' && <><ShieldCheck className="w-3.5 h-3.5 text-emerald-400" /><span>Record Verification</span></>}
                  {panelMode === 'ASSIGN_RELIEF' && <><Send className="w-3.5 h-3.5 text-sky-400" /><span>Notify Relief Provider</span></>}
                  {panelMode === 'TRACK_OPERATION' && <><ShieldCheck className="w-3.5 h-3.5 text-emerald-400" /><span>Provider Notified</span></>}
                </div>
                <div className="text-[10px] text-slate-400 truncate">
                  {selectedInst?.name || `${activeScenario.district} — Historical Reference (${activeScenario.sar_metadata.acquisition.slice(0, 7)})`}
                </div>
              </div>
            </div>
            <button onClick={() => setIsOverlayOpen(false)} className="p-1 text-slate-400 hover:text-white hover:bg-slate-800 rounded flex-shrink-0">
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Body */}
          <div className="p-4 overflow-y-auto space-y-3.5 text-xs flex-1">

            {/* AREA OVERVIEW */}
            {panelMode === 'AREA_OVERVIEW' && (
              <div className="space-y-3.5">
                {/* Scenario Stats (Historical / Simulated Reference) */}
                <div className="bg-amber-50 border border-amber-200 rounded-lg p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-black text-sm text-slate-900">{activeScenario.name}</span>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${severityBadge[activeScenario.severity] || 'bg-slate-100 text-slate-700 border-slate-200'}`}>
                      {activeScenario.severity}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                    <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 border border-amber-300 font-mono font-bold">
                      Historical reference · {activeScenario.id === 'sylhet' ? 'Jun 2024' : 'Aug 2024'}
                    </span>
                    <span className="text-amber-800">Not live flood telemetry</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-amber-200">
                    <div className="text-center p-2 bg-white rounded-lg border border-amber-100">
                      <div className="text-lg font-black text-red-600 font-mono">{(activeScenario.affected_population / 1000).toFixed(0)}K</div>
                      <div className="text-[10px] text-slate-500 font-semibold">2024 Event Est.</div>
                    </div>
                    <div className="text-center p-2 bg-white rounded-lg border border-amber-100">
                      <div className="text-lg font-black text-orange-600 font-mono">{activeScenario.water_depth.split(' ')[0]}</div>
                      <div className="text-[10px] text-slate-500 font-semibold">Modeled Depth (m)</div>
                    </div>
                  </div>
                  <div className="text-[11px] text-slate-600">
                    <span className="font-bold text-slate-800">Scenario Upazilas: </span>
                    {activeScenario.affected_upazilas.join(', ')}
                  </div>
                </div>

                {/* Satellite SAR Sensor Reference Metadata */}
                {activeScenario.sar_metadata && (
                  <div className="bg-slate-900 text-slate-200 rounded-lg p-3 space-y-2 border border-slate-800 shadow-md">
                    <div className="flex items-center justify-between border-b border-slate-800 pb-1.5">
                      <div className="flex items-center gap-1.5 font-bold text-sky-400 text-xs">
                        <span className="inline-flex rounded-full h-2 w-2 bg-amber-400" />
                        <span>Sentinel-1 SAR Reference</span>
                      </div>
                      <span className="text-[9px] bg-amber-950 text-amber-300 border border-amber-700 px-1.5 py-0.5 rounded font-mono font-bold">HISTORICAL 2024</span>
                    </div>
                    <p className="text-[10px] text-amber-200/90 leading-snug">
                      {activeScenario.sar_metadata.referenceNote}
                    </p>
                    <div className="grid grid-cols-2 gap-2 text-[10px]">
                      <div>
                        <span className="text-slate-400 block">Acquisition:</span>
                        <span className="font-mono text-white font-semibold">{activeScenario.sar_metadata.acquisition}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Polarization:</span>
                        <span className="font-mono text-white font-semibold">{activeScenario.sar_metadata.polarization}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Cloud Penetration:</span>
                        <span className="text-emerald-400 font-semibold font-mono">{activeScenario.sar_metadata.cloudPenetration}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Water Detection:</span>
                        <span className="text-sky-300 font-mono font-semibold">{activeScenario.sar_metadata.waterDetectionThreshold}</span>
                      </div>
                    </div>
                  </div>
                )}

                {/* Verification Points List */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <div className="font-black text-slate-900 text-[11px] uppercase tracking-wider">
                      Live DB Verification Points ({institutions.length})
                    </div>
                    <span className="text-[10px] text-slate-500">Click dot or row to contact</span>
                  </div>
                  {institutionsError && (
                    <InlineErrorAlert
                      message={institutionsError}
                      onRetry={() => void loadInstitutions(activeScenario.district)}
                    />
                  )}
                  <div className="space-y-1.5 max-h-52 overflow-y-auto">
                    {institutions.length === 0 && !institutionsError && (
                      <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-[11px] text-slate-500 text-center">
                        No verification institutions recorded for {activeScenario.district}.
                      </div>
                    )}
                    {nearbyPoints.map(inst => (
                      <div
                        key={inst.id}
                        onClick={() => {
                          setSelectedInst(inst);
                          setPanelMode('INSTITUTION_DETAILS');
                          map.current?.flyTo({ center: [inst.longitude, inst.latitude], zoom: 13.5, essential: true });
                        }}
                        className="p-2.5 bg-slate-50 hover:bg-emerald-50 border border-slate-200 hover:border-emerald-300 rounded-lg cursor-pointer flex items-center justify-between gap-2 transition-colors"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 flex-shrink-0" />
                          <span className="font-semibold text-slate-900 text-[11px] truncate">{inst.name}</span>
                        </div>
                        <div className="flex items-center gap-1.5 flex-shrink-0">
                          <span className="text-[10px] text-slate-400 font-mono">{inst.distance}km</span>
                          <ChevronRight className="w-3 h-3 text-slate-400" />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* INSTITUTION DETAILS */}
            {panelMode === 'INSTITUTION_DETAILS' && selectedInst && (
              <div className="space-y-3.5">
                <div className="bg-slate-50 border border-slate-200 rounded-lg p-3.5 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-slate-900 leading-snug">{selectedInst.name}</h3>
                      {selectedInst.bangla_name && <div className="text-xs text-slate-400 mt-0.5">{selectedInst.bangla_name}</div>}
                    </div>
                    <span className="px-2 py-0.5 bg-emerald-100 text-emerald-800 rounded text-[10px] font-bold flex-shrink-0 border border-emerald-200">
                      {selectedInst.type}
                    </span>
                  </div>
                  <div className="pt-2 border-t border-slate-200 space-y-1.5 text-xs">
                    <div className="flex justify-between text-slate-600">
                      <span>Address:</span>
                      <strong className="text-slate-900 text-right max-w-[65%]">{selectedInst.address || `${selectedInst.upazila}, ${selectedInst.district}`}</strong>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Capacity:</span>
                      <strong className="text-slate-900">~{selectedInst.capacity_est} persons</strong>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Distance:</span>
                      <strong className="text-emerald-700">{calculateDistance(activeScenario.center.lat, activeScenario.center.lon, selectedInst.latitude, selectedInst.longitude)} km</strong>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>DB Status:</span>
                      <strong className="text-slate-900">{selectedInst.verification_status}</strong>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Source:</span>
                      <strong className="text-slate-700 text-right">{selectedInst.source || 'BANBEIS / OSM'}</strong>
                    </div>
                    {selectedInst.last_verified_at && (
                      <div className="flex justify-between text-slate-600">
                        <span>Last Verified:</span>
                        <strong className="text-slate-700">{formatDate(selectedInst.last_verified_at)}</strong>
                      </div>
                    )}
                  </div>
                </div>

                <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-bold text-emerald-900 flex items-center gap-1.5">
                      <Phone className="w-3.5 h-3.5" /> Contact Authority
                    </span>
                    <span className="font-mono font-bold text-xs text-emerald-800">{selectedInst.phone}</span>
                  </div>
                  <a
                    href={`tel:${selectedInst.phone}`}
                    className="w-full py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold text-xs flex items-center justify-center gap-1.5 transition-colors"
                  >
                    <Phone className="w-3.5 h-3.5" /> Call Institution Now
                  </a>
                </div>

                <button
                  onClick={() => setPanelMode('VERIFY_FORM')}
                  className="w-full py-2.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg font-bold text-xs flex items-center justify-center gap-2 transition-colors"
                >
                  <ShieldCheck className="w-4 h-4 text-emerald-400" />
                  Verify Flood Situation with Institution →
                </button>
              </div>
            )}

            {/* VERIFY FORM */}
            {panelMode === 'VERIFY_FORM' && selectedInst && (
              <form onSubmit={handleConfirmVerification} className="space-y-3.5">
                <div>
                  <label className="block text-slate-800 font-bold mb-1">Flood Condition Reported</label>
                  <select value={verifyCondition} onChange={e => setVerifyCondition(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 bg-white">
                    <option value="SEVERELY_FLOODED">Severely Flooded — Families cut off</option>
                    <option value="PARTIALLY_FLOODED">Partially Flooded — Roads underwater</option>
                    <option value="EVACUATED">Evacuated to shelter</option>
                    <option value="SAFE">Safe / Receding</option>
                  </select>
                </div>

                <div>
                  <label className="block text-slate-800 font-bold mb-1.5">Confirmed Urgent Needs</label>
                  <div className="grid grid-cols-2 gap-1.5">
                    {['Food', 'Drinking Water', 'Medicine', 'Shelter', 'Boat Evacuation'].map(need => (
                      <label key={need} className="flex items-center gap-1.5 text-slate-700 cursor-pointer text-xs">
                        <input type="checkbox" checked={verifyNeeds.includes(need)}
                          onChange={e => setVerifyNeeds(e.target.checked ? [...verifyNeeds, need] : verifyNeeds.filter(n => n !== need))}
                          className="rounded border-slate-300" />
                        {need}
                      </label>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-slate-800 font-bold mb-1">People (above 18)</label>
                    <input type="number" min="0" required value={verifyPeople}
                      onChange={e => setVerifyPeople(parseInt(e.target.value) || 0)}
                      className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 font-mono text-slate-900 text-xs" />
                  </div>
                  <div>
                    <label className="block text-slate-800 font-bold mb-1">Children (below 18)</label>
                    <input type="number" min="0" required value={verifyChildren}
                      onChange={e => setVerifyChildren(parseInt(e.target.value) || 0)}
                      className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 font-mono text-slate-900 text-xs" />
                  </div>
                </div>

                <div>
                  <label className="block text-slate-800 font-bold mb-1">Field Observation Notes</label>
                  <textarea rows={2} value={verifyNotes} onChange={e => setVerifyNotes(e.target.value)}
                    placeholder="Observations from contact person..."
                    className="w-full border border-slate-300 rounded-lg p-2 text-xs text-slate-900 resize-none" />
                </div>

                <button type="submit" disabled={submittingVerify}
                  className="w-full py-2.5 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-lg font-bold text-xs flex items-center justify-center gap-1.5 transition-colors">
                  <CheckCircle2 className="w-4 h-4" />
                  {submittingVerify ? 'Submitting…' : 'Confirm Verification & Proceed'}
                </button>
                {verifyError && (
                  <InlineErrorAlert
                    message={verifyError}
                    onRetry={() => void submitVerification()}
                    disabled={submittingVerify}
                  />
                )}
              </form>
            )}

            {/* ASSIGN RELIEF */}
            {panelMode === 'ASSIGN_RELIEF' && (
              <form onSubmit={handleAssignRelief} className="space-y-3.5">
                <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg">
                  <div className="font-bold text-emerald-900 text-xs flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" /> Ground Verification Completed
                  </div>
                  <div className="text-[11px] text-emerald-700 mt-0.5">
                    {selectedInst?.upazila || activeScenario.district}, {selectedInst?.district || activeScenario.district} • {verifyPeople} People (above 18) • {verifyChildren} Children (below 18)
                  </div>
                </div>

                {providersError && (
                  <InlineErrorAlert
                    message={providersError}
                    onRetry={() => void loadProviders()}
                  />
                )}

                <div>
                  <label className="block text-slate-800 font-bold mb-1">Select Relief Provider</label>
                  <select value={selectedProviderId} onChange={e => setSelectedProviderId(parseInt(e.target.value))}
                    disabled={providers.length === 0}
                    className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 bg-white">
                    {providers.length > 0 ? providers.map(p => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    )) : (
                      <option value="">No verified providers available</option>
                    )}
                  </select>
                </div>

                <div className="space-y-1.5 bg-slate-50 border border-slate-200 p-3 rounded-lg">
                  <div className="font-bold text-slate-800 text-[11px] uppercase tracking-wider">Cargo Allocation</div>
                  <div className="grid grid-cols-3 gap-1.5">
                    {[
                      { label: 'Food Packs', val: foodQuantity, set: setFoodQuantity },
                      { label: 'Water (L)', val: waterQuantity, set: setWaterQuantity },
                      { label: 'Med Kits', val: medQuantity, set: setMedQuantity },
                    ].map(f => (
                      <div key={f.label}>
                        <label className="block text-[10px] text-slate-600 mb-0.5">{f.label}</label>
                        <input type="number" min="1" value={f.val}
                          onChange={e => f.set(parseInt(e.target.value) || 0)}
                          className="w-full border border-slate-300 rounded px-1.5 py-1 font-mono text-slate-900 text-xs" />
                      </div>
                    ))}
                  </div>
                </div>

                <button type="submit" disabled={submittingAssign || providers.length === 0}
                  className="w-full py-2.5 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white rounded-lg font-bold text-xs flex items-center justify-center gap-2 transition-colors">
                  <Send className="w-4 h-4 text-sky-400" />
                  {submittingAssign ? 'Notifying Provider…' : 'Notify Provider'}
                </button>
                {assignError && (
                  <InlineErrorAlert
                    message={assignError}
                    onRetry={() => void submitAssignRelief()}
                    disabled={submittingAssign}
                  />
                )}
              </form>
            )}

            {/* TRACK OPERATION */}
            {panelMode === 'TRACK_OPERATION' && (
              <div className="space-y-3.5">
                <div className="bg-slate-50 border border-slate-200 rounded-lg p-3.5 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-900">
                      {activeAssignment ? `Operation #${activeAssignment.id}` : 'Provider Notified'}
                    </span>
                    <StatusBadge status={activeAssignment?.status || 'ASSIGNED'} size="sm" />
                  </div>

                  <div className="text-xs space-y-1 pt-1 border-t border-slate-200">
                    <div className="flex justify-between text-slate-600">
                      <span>Destination:</span>
                      <strong className="text-slate-900 text-right">
                        {activeAssignment ? `${activeAssignment.destination_upazila}, ${activeAssignment.destination_district}` : activeScenario.district}
                      </strong>
                    </div>
                    <div className="flex justify-between text-slate-600"><span>Provider:</span><strong className="text-slate-900 text-right max-w-[60%] truncate">{activeAssignment?.provider_name || 'Relief Provider'}</strong></div>
                    <div className="flex justify-between text-slate-600"><span>Cargo:</span><strong className="text-slate-900">{foodQuantity} Food · {waterQuantity}L Water</strong></div>
                  </div>
                </div>

                {deliveryError && (
                  <InlineErrorAlert
                    message={deliveryError}
                    onRetry={() => void handleCompleteDelivery()}
                    disabled={submittingDelivery}
                  />
                )}

                <div className="space-y-2">
                  {activeAssignment?.status !== 'DELIVERED' && (
                    <>
                      <a
                        href={`tel:${selectedInst?.phone || '+880 1711-223344'}`}
                        className="w-full py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold text-xs flex items-center justify-center gap-1.5 transition-colors"
                      >
                        <Phone className="w-3.5 h-3.5" /> Call Institution Now
                      </a>

                      <button onClick={handleCompleteDelivery} disabled={submittingDelivery}
                        className="w-full py-2.5 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white rounded-lg font-bold text-xs flex items-center justify-center gap-1.5 transition-colors">
                        <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                        {submittingDelivery ? 'Confirming Delivery…' : 'Confirm Ground Delivery'}
                      </button>
                    </>
                  )}
                  {activeAssignment?.status === 'DELIVERED' && (
                    <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-center text-emerald-800 font-bold text-xs">
                      ✓ Delivery Confirmed & Verified on Ground
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Reopen button when tab is closed (Desktop) */}
      {!isOverlayOpen && (
        <button
          onClick={() => setIsOverlayOpen(true)}
          className="pointer-events-auto hidden md:flex px-3 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold rounded-lg shadow-lg items-center gap-1.5 transition-colors"
        >
          <AlertTriangle className="w-3.5 h-3.5 text-red-400" />
          <span>Open Command Panel</span>
        </button>
      )}
      </div>
      </div>
    </div>
  );
};
