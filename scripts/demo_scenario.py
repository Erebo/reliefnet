"""
ReliefNet — The demonstration scenario: a fictional ten-day flood in Feni and Noakhali.

Everything here is invented. The organisations' names are real, but their staff,
stock and deliveries are not, and phone numbers use the retired 011 prefix so
that none of them reaches anybody. Rows are saved with `is_demo_data` set.

Times are hours before seeding. Each report's details are only what its message
states, as the app itself would have saved them.
"""

# name, Bangla name, type, contact, phone, address, upazilas, stock as (category, item, total, unit)
PROVIDERS = [
    ("Bangladesh Red Crescent Society (BDRCS) - Feni Unit", "বাংলাদেশ রেড ক্রিসেন্ট সোসাইটি, ফেনী ইউনিট", "LOCAL_NGO",
     "Kamal Hossain", "+8801199204518", "Jail Road, Feni",
     ["Sonagazi", "Feni Sadar", "Parshuram", "Fulgazi", "Chhagalnaiya"], [
         ("FOOD", "Dry Food Pack (10 kg)", 1850, "packages"),
         ("WATER", "Drinking Water (5 L)", 4200, "containers"),
         ("MEDICINE", "First Aid & Saline Kit", 640, "kits"),
         ("BOAT", "Inflatable Rescue Boat", 9, "boats"),
     ]),
    ("BRAC Humanitarian Response Team", "ব্র্যাক মানবিক সহায়তা দল", "INGO",
     "Nasrin Sultana", "+8801199317742", "Trunk Road, Feni",
     ["Sonagazi", "Fulgazi", "Parshuram", "Daganbhuiyan", "Companiganj"], [
         ("FOOD", "Family Food Basket (7 days)", 1200, "packages"),
         ("MEDICINE", "Diarrhoea Treatment Kit", 480, "kits"),
         ("HYGIENE", "Women & Child Hygiene Kit", 950, "kits"),
         ("WATER", "Jerrycan with Purifying Tablets", 1600, "containers"),
     ]),
    ("As-Sunnah Foundation Flood Relief Unit", "আস-সুন্নাহ ফাউন্ডেশন ত্রাণ দল", "LOCAL_NGO",
     "Abdul Karim", "+8801199426083", "Mohipal, Feni",
     ["Sonagazi", "Feni Sadar", "Fulgazi", "Chhagalnaiya", "Daganbhuiyan"], [
         ("FOOD", "Rice, Lentil & Oil Bag (15 kg)", 2400, "packages"),
         ("WATER", "Bottled Water (5 L)", 3500, "containers"),
         ("SHELTER", "Waterproof Tarpaulin", 720, "sheets"),
     ]),
    ("Feni District Relief Office", "জেলা ত্রাণ ও পুনর্বাসন কার্যালয়, ফেনী", "GOV",
     "Mahbubur Rahman", "+8801199538160", "DC Office Complex, Feni",
     ["Sonagazi", "Feni Sadar", "Parshuram", "Fulgazi", "Chhagalnaiya", "Daganbhuiyan"], [
         ("FOOD", "Puffed Rice & Molasses Pack", 3000, "packages"),
         ("SHELTER", "Family Tent", 260, "tents"),
         ("BOAT", "Engine Boat (12 seats)", 14, "boats"),
     ]),
    ("Muhuri River Youth Volunteers", "মুহুরী নদী যুব স্বেচ্ছাসেবক", "VOLUNTEER",
     "Tanvir Ahmed", "+8801199641295", "Parshuram Bazar, Feni",
     ["Parshuram", "Fulgazi", "Chhagalnaiya"], [
         ("BOAT", "Country Boat", 11, "boats"),
         ("VOLUNTEER", "Trained Rescue Volunteer", 85, "persons"),
         ("FOOD", "Cooked Meal Box", 600, "packages"),
     ]),
    ("Noakhali Coastal Relief Network", "নোয়াখালী উপকূলীয় ত্রাণ নেটওয়ার্ক", "LOCAL_NGO",
     "Farhana Akter", "+8801199752846", "Basurhat, Companiganj, Noakhali",
     ["Companiganj", "Subarnachar"], [
         ("FOOD", "Dry Food Pack (5 kg)", 420, "packages"),
         ("WATER", "Drinking Water (5 L)", 390, "containers"),
         ("MEDICINE", "First Aid & Saline Kit", 110, "kits"),
     ]),
]

# key: provider, (upazila, district, place, lat, lon), priority, status, hours ago: created, dispatched, delivered,
# manifest by category, households served, note. Reports name the convoy that serves them.
CONVOYS = {
    "sonagazi-1": ("Red Crescent", ("Sonagazi", "Feni", "Char Chandia Government Primary School", 22.8215, 91.3785),
                   "CRITICAL", "DELIVERED", 171, 168.5, 164, {"FOOD": 220, "WATER": 540, "MEDICINE": 60}, 187,
                   "Handed over at the school; the head teacher checked families off the ward list."),
    "fulgazi-1": ("As-Sunnah", ("Fulgazi", "Feni", "Munshirhat Bazar", 23.1010, 91.4310),
                  "HIGH", "DELIVERED", 122, 119.5, 116, {"FOOD": 310, "WATER": 780, "SHELTER": 90}, 264,
                  "Two trucks as far as the bazar, then rickshaw vans to three villages."),
    "parshuram-1": ("Relief Office", ("Parshuram", "Feni", "Parshuram Govt College", 23.1980, 91.4400),
                    "CRITICAL", "DELIVERED", 97.5, 96.4, 93, {"FOOD": 240, "SHELTER": 45, "BOAT": 4}, 203,
                    "Families moved from the embankment to the college; tents put up in the field."),
    "daganbhuiyan-1": ("BRAC", ("Daganbhuiyan", "Feni", "Rajapur Union Parishad", 22.9560, 91.3010),
                       "HIGH", "DELIVERED", 73, 70.5, 67.5, {"FOOD": 180, "WATER": 360, "MEDICINE": 75, "HYGIENE": 120}, 156,
                       "Health team treated 41 people for diarrhoea during the handover."),
    "fenisadar-1": ("As-Sunnah", ("Feni Sadar", "Feni", "Feni Central High School", 23.0162, 91.3970),
                    "HIGH", "DELIVERED", 50, 48.2, 45.5, {"FOOD": 260, "WATER": 650}, 231,
                    "Served from the school shelter in two shifts."),
    "sonagazi-2": ("Red Crescent", ("Sonagazi", "Feni", "Mangalkandi High School & Cyclone Shelter", 22.8942, 91.3748),
                   "CRITICAL", "DELIVERED", 33, 31.4, 28.5, {"FOOD": 190, "WATER": 480, "MEDICINE": 85}, 168,
                   "Boat run from Sonagazi Sadar; road still under two feet of water."),
    "parshuram-2": ("Muhuri River", ("Parshuram", "Feni", "Mirzanagar Union", 23.2310, 91.4480),
                    "CRITICAL", "IN_TRANSIT", 6.5, 5.2, None, {"BOAT": 5, "VOLUNTEER": 24, "FOOD": 150}, 64,
                    "Boats left Parshuram Bazar; heading for the embankment road."),
    "chhagalnaiya-1": ("Relief Office", ("Chhagalnaiya", "Feni", "Chhagalnaiya Govt Pilot High School", 23.0360, 91.5080),
                       "HIGH", "DISPATCHED", 9, 3.1, None, {"FOOD": 210, "SHELTER": 60}, 97,
                       "Truck convoy by the Chhagalnaiya road."),
    "companiganj-1": ("BRAC", ("Companiganj", "Noakhali", "Musapur Union High School & Cyclone Shelter", 22.7350, 91.2850),
                      "HIGH", "PREPARING", 3.4, None, None, {"FOOD": 140, "WATER": 300, "HYGIENE": 80}, 88,
                      "Loading at the Feni warehouse."),
}

# hours ago, upazila, union, lat, lon, name, message, needs, severity, households, trapped, status or convoy
S, F, W, M, B, H = "Sonagazi", "Food", "Water", "Medicine", "Boat Rescue", "Shelter"
REPORTS = [
    # The first days: Sonagazi's low chars
    (218, S, "Char Dorbesh", 22.8312, 91.4105, "Abul Kashem", "চর দরবেশে জোয়ারের পানি উঠানে চলে আসছে, এখনো ঘরে ঢুকে নাই।", [], "MODERATE", None, False, "RESOLVED"),
    (196, S, "Char Chandia", 22.8224, 91.3769, "Rahima Begum", "চর চান্দিয়ায় ৪০ পরিবারের ঘরে পানি, চুলা জ্বলে না। শুকনা খাবার আর খাবার পানি দরকার।", [W, F], "SEVERE", 40, False, "sonagazi-1"),
    (178, S, "Char Chandia", 22.8178, 91.3812, "Md. Selim", "Char Chandia te 25 poribar pani bondi, khabar r osudh lagbe. baccha der jor.", [F, M, B], "CRITICAL", 25, True, "sonagazi-1"),
    (174, S, "Sonagazi Sadar", 22.8503, 91.3897, "Jahanara Khatun", "সোনাগাজী সদরে নলকূপ ডুবে গেছে, ৩০ পরিবারের খাবার পানি নাই।", [W], "MODERATE", 30, False, "sonagazi-1"),
    # The Muhuri rises: Fulgazi, then Parshuram
    (149, "Fulgazi", "Munshirhat", 23.1022, 91.4301, "Nur Islam", "ফুলগাজীর মুন্সীরহাটে ৬০ পরিবার পানিতে, খাবার ও ত্রিপল দরকার।", [F, H], "SEVERE", 60, False, "fulgazi-1"),
    (141, "Fulgazi", "Anandapur", 23.0810, 91.4190, "Shahadat Hossain", "Fulgazi Anandapur e 35 family r ghor e pani, khabar pani nai.", [W], "MODERATE", 35, False, "fulgazi-1"),
    (128, "Fulgazi", "Amjadhat", 23.1406, 91.4587, "Morium Akter", "ফুলগাজী আমজাদহাটে ৪৫ পরিবার দুই দিন ধরে না খেয়ে আছে, খাবার পাঠান।", [F], "MODERATE", 45, False, "fulgazi-1"),
    (124, "Fulgazi", None, 23.1290, 91.4420, "Anonymous", "Fulgazi te relief kobe dibe? sobai jante chay", [], "LOW", None, False, "REJECTED"),
    (101, "Parshuram", "Chithalia", 23.1720, 91.4408, "Delwar Hossain", "পরশুরাম চিথলিয়ায় বাঁধ ভেঙে গেছে, ৫০ পরিবার ঘরের চালে আটকা। নৌকা পাঠান।", [B], "CRITICAL", 50, True, "parshuram-1"),
    (100, "Parshuram", "Parshuram Sadar", 23.2101, 91.4412, "Ayesha Siddika", "Parshuram bazar er pashe 30 ta poribar atka, nouka ar khabar lagbe taratari", [F, B], "CRITICAL", 30, True, "parshuram-1"),
    (98.5, "Parshuram", "Boxmahmud", 23.1870, 91.4120, "Jashim Uddin", "পরশুরাম বক্সমাহমুদে ২২ পরিবারের ঘর ভেঙে গেছে, থাকার জায়গা নাই।", [H], "MODERATE", 22, False, "parshuram-1"),
    (79, "Daganbhuiyan", "Rajapur", 22.9571, 91.3022, "Kulsum Begum", "দাগনভূঞা রাজাপুরে বাচ্চাদের ডায়রিয়া ছড়াচ্ছে, স্যালাইন আর বিশুদ্ধ পানি দরকার। ২৮ পরিবার।", [W, M], "SEVERE", 28, False, "daganbhuiyan-1"),
    (76, "Daganbhuiyan", "Yakubpur", 22.9042, 91.3230, "Rafiqul Islam", "Daganbhuiyan Yakubpur e 32 poribar er khabar shesh, please khabar pathan", [F], "MODERATE", 32, False, "daganbhuiyan-1"),
    (74.5, "Daganbhuiyan", None, 22.9380, 91.3410, "Shirin Akter", "দাগনভূঞায় মহিলা ও শিশুদের জন্য ওষুধ দরকার, ১৮ পরিবার স্কুলে আছি।", [M], "MODERATE", 18, False, "daganbhuiyan-1"),
    (57, "Feni Sadar", "Fazilpur", 22.9570, 91.4590, "Mizanur Rahman", "ফেনী সদরের ফাজিলপুরে ৭০ পরিবার পানিবন্দি, খাবার আর পানি নাই।", [W, F, B], "CRITICAL", 70, True, "fenisadar-1"),
    (54, "Feni Sadar", "Kazirbag", 23.0390, 91.4020, "Salma Khatun", "Feni sadar Kazirbag e rasta dube gese, 26 poribar er khabar dorkar", [F], "MODERATE", 26, False, "fenisadar-1"),
    (52, "Feni Sadar", "Sharshadi", 23.0210, 91.3480, "Imran Hossain", "ফেনী সদর শর্শদিতে ৩৮ পরিবারের বিশুদ্ধ পানি দরকার।", [W], "MODERATE", 38, False, "fenisadar-1"),
    (47, None, None, 23.0160, 91.3960, "Anonymous", "ফেনী শহরে কারেন্ট নাই কেন?", [], "LOW", None, False, "REJECTED"),
    (38, S, "Mangalkandi", 22.8951, 91.3739, "Nurul Amin", "সোনাগাজী মঙ্গলকান্দিতে ৪৮ পরিবার আটকা, খাবার আর স্যালাইন লাগবে।", [F, M, B], "CRITICAL", 48, True, "sonagazi-2"),
    (36, S, "Motobi", 22.8702, 91.3661, "Fatema Begum", "Sonagazi Motobi te 27 poribar er khabar pani nai, tubewell dube gese", [W], "MODERATE", 27, False, "sonagazi-2"),
    (34.5, S, "Mangalkandi", 22.8893, 91.3771, "Habibur Rahman", "মঙ্গলকান্দি স্কুলে ৩৪ পরিবার আশ্রয় নিছে, খাবার শেষ।", [F], "MODERATE", 34, False, "sonagazi-2"),
    # On the way now
    (11, "Chhagalnaiya", "Pathannagar", 23.0030, 91.4790, "Aminul Haque", "ছাগলনাইয়া পাঠাননগরে ৫২ পরিবারের ঘরে কোমর পানি, খাবার ও থাকার জায়গা দরকার।", [F, H], "SEVERE", 52, False, "chhagalnaiya-1"),
    (10, "Chhagalnaiya", "Radhanagar", 23.0120, 91.5280, "Rubina Yasmin", "Chhagalnaiya Radhanagar e 45 poribar er khabar nai, ghor e pani", [F], "MODERATE", 45, False, "chhagalnaiya-1"),
    (7.5, "Parshuram", "Mirzanagar", 23.2322, 91.4471, "Saiful Islam", "পরশুরাম মির্জানগরে ৩৬ পরিবার ছাদে আটকা, পানি বাড়তেছে, নৌকা দরকার।", [B], "CRITICAL", 36, True, "parshuram-2"),
    (7, "Parshuram", "Mirzanagar", 23.2255, 91.4530, "Hosne Ara", "Mirzanagar Parshuram e 28 ta family atka pore ase, boat ar khabar lagbe", [F, B], "CRITICAL", 28, True, "parshuram-2"),
    (4.2, "Companiganj", "Musapur", 22.7361, 91.2839, "Belal Uddin", "কোম্পানীগঞ্জ মুছাপুরে ৮৮ পরিবার আশ্রয়কেন্দ্রে, খাবার ও পানি দরকার।", [W, F], "SEVERE", 88, False, "companiganj-1"),
    # Waiting
    (19, "Subarnachar", "Char Jabbar", 22.7010, 91.1590, "Golam Mostafa", "সুবর্ণচর চরজব্বারে ১২০ পরিবারের ঘরে পানি, খাবার আর বিশুদ্ধ পানি নাই।", [W, F], "SEVERE", 120, False, "VERIFIED"),
    (16.5, "Subarnachar", "Char Clerk", 22.6420, 91.1120, "Marufa Akter", "Subarnachar Char Clerk e 65 poribar er ghor vese gese, tripol ar khabar dorkar", [F, H], "SEVERE", 65, False, "VERIFIED"),
    (14, "Feni Sadar", "Lemua", 22.9530, 91.4310, "Shafiqul Alam", "ফেনী সদর লেমুয়ায় ৪২ পরিবার পানিবন্দি, খাবার দরকার।", [F, B], "CRITICAL", 42, True, "VERIFIED"),
    (12.5, "Fulgazi", "GM Hat", 23.0620, 91.4390, "Parvin Sultana", "Fulgazi GM Hat e 5 jon er diarrhoea, saline ar doctor dorkar", [M], "SEVERE", None, False, "PENDING_VERIFICATION", 5),
    (9.5, S, "Char Majlishpur", 22.8852, 91.3979, "Abdur Rahim", "সোনাগাজী চর মজলিশপুরে রাস্তা ডুবে ৩৩ পরিবার আটকা, নৌকা ও ওষুধ দরকার।", [M, B], "CRITICAL", 33, True, "VERIFIED"),
    (8, S, "Char Majlishpur", 22.8846, 91.3984, "Kohinoor Begum", "সোনাগাজী চর মজলিশপুরে রাস্তা ডুবে আমরা ৩৩ পরিবার আটকা, নৌকা দরকার।", [B], "CRITICAL", 33, True, "UNVERIFIED"),
    (6, "Daganbhuiyan", "Sindurpur", 22.9620, 91.2800, "Monir Hossain", "Daganbhuiyan Sindurpur e 24 poribar khabar pani pacche na 2 din", [W], "MODERATE", 24, False, "VERIFIED"),
    (5, "Chhagalnaiya", "Shubhapur", 22.9760, 91.5490, "Laila Arjumand", "ছাগলনাইয়া শুভপুরে গর্ভবতী মহিলা অসুস্থ, হাসপাতালে নিতে নৌকা লাগবে।", [B], "CRITICAL", None, False, "PENDING_VERIFICATION"),
    (3.7, "Parshuram", "Chithalia", 23.1695, 91.4432, "Kamrul Hasan", "পরশুরাম চিথলিয়ায় ৩১ পরিবারের ঘরে আবার পানি ঢুকছে, খাবার দরকার।", [F], "MODERATE", 31, False, "UNVERIFIED"),
    (2.6, "Companiganj", "Char Elahi", 22.7052, 91.2948, "Yasmin Ara", "Companiganj Noakhali Char Elahi te 55 poribar er khabar ar osudh lagbe", [F, M], "SEVERE", 55, False, "UNVERIFIED"),
    (1.4, "Feni Sadar", "Dharmapur", 23.0480, 91.4210, "Touhid Islam", "Feni sadar Dharmapur e pani bartese, ekhono sobai nirapod", [], "MODERATE", None, False, "UNVERIFIED"),
    (0.6, S, "Char Dorbesh", 22.8296, 91.4133, "Nasima Akter", "চর দরবেশে ১৯ পরিবার ঘরের চালে, দ্রুত নৌকা পাঠান, বাচ্চারা কাঁদতেছে।", [B], "CRITICAL", 19, False, "UNVERIFIED"),
]
