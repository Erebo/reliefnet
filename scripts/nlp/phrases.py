"""
ReliefNet NLP — Phrases that training messages are assembled from.

Each line is `flags|phrase`. The flags are the facts the phrase states:

  W F M B S   needs drinking water, food, medicine, a boat or rescue, shelter
  T           people cannot get out (always given with B)
  D           lives are in danger now
  I           someone is ill or injured
  L           flooding is happening

A phrase with no flags states none of them. Those matter as much as the rest:
they teach the model that "urgent", "we have food" or "the water has gone
down" is not a need. {H} is a number of families, {N} a number of people and
{X} a number that is not a headcount.
"""

BANGLA = """
W|খাওয়ার পানি নাই
W|বিশুদ্ধ পানি দরকার
W|বিশুদ্ধ পানির খুব অভাব
W|খাবার পানি শেষ হয়ে গেছে
W|টিউবওয়েল ডুবে গেছে, খাওয়ার পানি পাচ্ছি না
W|কলের পানি নষ্ট, খাওয়া যায় না
W|এক ফোঁটা খাওয়ার পানি নেই
W|পানি বিশুদ্ধকরণ ট্যাবলেট লাগবে
W|বোতলের পানি পাঠান
W|সুপেয় পানির সংকট
W|নিরাপদ পানি পাঠালে ভালো হয়
W|বাচ্চারা পিপাসায় কাঁদছে
F|খাবার নাই
F|শুকনো খাবার দরকার
F|চিড়া মুড়ি গুড় পাঠান
F|চাল ডাল শেষ
F|ঘরে এক মুঠো চালও নেই
F|{X} দিন ধরে না খেয়ে আছি
F|কাল থেকে কেউ কিছু খায়নি
F|বাচ্চার দুধ লাগবে
F|শিশুখাদ্য দরকার
F|রান্না করার উপায় নাই, শুকনা খাবার লাগবে
F|খাদ্য সংকট চলছে
F|খাবারের ব্যবস্থা করেন
F|ত্রাণের খাবার পাইনি এখনো
F|আটা তেল লবণ লাগবে
F|পেটে ভাত নাই
FW|খাবার ও বিশুদ্ধ পানি প্রয়োজন
FW|খাবার পানি কিছুই নাই
FW|শুকনো খাবার আর খাওয়ার পানি পাঠান
WF|পানি আর খাবার দুইটাই শেষ
FM|খাবার আর ওষুধ লাগবে
WM|খাওয়ার পানি আর স্যালাইন দরকার
FWM|খাবার, পানি, ওষুধ কিছুই নেই
FS|খাবার আর থাকার জায়গা দরকার
M|ওষুধ লাগবে
M|ঔষধ শেষ হয়ে গেছে
M|খাবার স্যালাইন দরকার
M|ডাক্তার পাঠান
M|প্রেশারের ওষুধ পাচ্ছি না
M|মায়ের ইনসুলিন শেষ
M|প্রাথমিক চিকিৎসার জিনিস লাগবে
M|মেডিকেল টিম দরকার
M|নাপা আর স্যালাইন পাঠান
MI|ডায়রিয়া শুরু হয়েছে, স্যালাইন লাগবে
MI|বাচ্চার জ্বর, ওষুধ নাই
MI|বাবা অসুস্থ, ডাক্তার দেখাতে হবে
MI|একজনের পা কেটে গেছে, চিকিৎসা দরকার
MI|সাপে কেটেছে, এন্টিভেনম লাগবে
I|অনেকের ডায়রিয়া
I|পাতলা পায়খানা হচ্ছে সবার
I|বাচ্চার গায়ে অনেক জ্বর
I|আমার মা খুব অসুস্থ
I|দাদি বিছানা থেকে উঠতে পারছে না, শরীর খুব খারাপ
I|{X} জনের কলেরা দেখা দিয়েছে
I|চুলকানি আর জ্বরে ভুগছে মানুষ
I|গাছ পড়ে একজন আহত
B|নৌকা লাগবে
B|একটা নৌকা পাঠান
B|স্পিডবোট দরকার
B|ট্রলার পাঠান তাড়াতাড়ি
B|আমাদের উদ্ধার করেন
B|উদ্ধারকারী দল পাঠান
B|আমাদের এখান থেকে নিয়ে যান
B|নৌকা ছাড়া যাওয়ার উপায় নাই, নৌকা চাই
BT|পানিবন্দী হয়ে আছি
BT|{H} পরিবার পানিবন্দী
BT|{H}টি পরিবার পানিবন্দি অবস্থায় আছে
BT|আমরা {N} জন আটকে আছি
BT|{N} জন মানুষ ছাদে আটকা পড়েছি
BT|ঘর থেকে বের হতে পারছি না
BT|ছাদের উপর উঠে বসে আছি, নামতে পারছি না
BT|চারদিকে পানি, কোথাও যেতে পারছি না
BT|বৃদ্ধ মা বাবা ঘরে আটকা
BT|স্কুলের দোতলায় আটকে আছি
BT|রাস্তা ডুবে গেছে, বের হওয়ার পথ নাই
BT|গাছের ডালে বসে আছি
BTD|আমাদের বাঁচান, আটকা পড়ছি
BTD|টিনের চালে বসে আছি, ঘর ভেঙে যাচ্ছে
BTD|পানি গলা সমান, আটকে আছি
BD|বাচ্চা স্রোতে ভেসে গেছে
D|জান বাঁচান
D|আমাদের বাঁচান
D|বাঁচাও
D|মারা যাব আমরা
D|ডুবে যাচ্ছি
D|আমার ভাই পানিতে ভেসে গেছে, পাচ্ছি না
D|দেয়াল ধসে পড়ছে, ভিতরে মানুষ
D|নাক পর্যন্ত পানি, আর টিকতে পারব না
D|একজন ডুবে মারা গেছে, আরো মারা যাবে
S|থাকার জায়গা নাই
S|আশ্রয় দরকার
S|তাঁবু লাগবে
S|ত্রিপল পাঠান
S|পলিথিন দরকার
S|ঘর ভেঙে গেছে, খোলা আকাশের নিচে আছি
S|আশ্রয়কেন্দ্রে জায়গা নাই
S|মাথা গোঁজার ঠাঁই নাই
S|রাস্তার উপর রাত কাটাচ্ছি
S|বাঁধের উপর থাকতেছি, ছাউনি নাই
S|কোথায় আশ্রয় নিব, আশ্রয়কেন্দ্র কোনটা খোলা
SL|ঘরে পানি, থাকার উপায় নাই
L|পানি বাড়ছে
L|পানি বাড়তেছে খুব দ্রুত
L|ঘরে পানি ঢুকে গেছে
L|কোমর সমান পানি
L|হাঁটু পানি উঠানে
L|পানি {X} ফুট
L|রাস্তাঘাট সব ডুবে গেছে
L|বন্যার পানি ঢুকছে
L|বেড়িবাঁধ ভেঙে গেছে
L|নদীর পানি বিপদসীমার উপরে
L|সব তলায় গেছে
L|ধানের জমি ডুবে গেছে
L|মাছের ঘের ভেসে গেছে
L|গরু ছাগল নিয়ে বিপদে আছি, উঠানে পানি
L|বাজার এলাকা প্লাবিত
L|{X} দিন ধরে পানি জমে আছে
L|বন্যা পরিস্থিতি খারাপ
|ভাই সাহায্য করেন
|জরুরি
|জরুরী সাহায্য দরকার
|তাড়াতাড়ি আসেন
|দয়া করে আসুন
|আল্লাহর ওয়াস্তে সাহায্য করেন
|খুব বিপদে আছি
|কেউ আসে নাই এখনো
|এখনো কোনো ত্রাণ পাইনি
|কারেন্ট নাই
|মোবাইলের চার্জ শেষ
|ফোন দিয়েন এই নাম্বারে
|দাদির বয়স {X}
|{X} দিন হয়ে গেল
|দুইটা ছোট বাচ্চা আছে
|আমার বউ গর্ভবতী
|বৃদ্ধ মানুষ আছে সাথে
|খাবার আছে
|খাবার লাগবে না
|খাওয়ার পানি আছে
|ওষুধ পেয়েছি
|চাল ডাল পেয়েছি, ধন্যবাদ
|নৌকা আছে আমাদের
|নৌকা লাগবে না
|আশ্রয়কেন্দ্রে আছি, ভালো আছি
|আমরা নিরাপদে আছি
|গতকাল উদ্ধার হয়েছি
|কেউ অসুস্থ না
|কেউ আটকা নাই
|পানি নেমে গেছে
|পানি কমে গেছে, এখন ভালো আছি
|এখানে বন্যা হয় নাই
|ত্রাণ পেয়েছি
|সবাই ভালো আছি
|আসসালামু আলাইকুম
|ধন্যবাদ ভাই
|ত্রাণ কবে দিবেন
|তালিকায় নাম তুলতে কী করতে হবে
|আমি স্বেচ্ছাসেবক, কাজ করতে চাই
|আমার কাছে নৌকা আছে, কারো লাগলে বলেন
|আমরা খাবার বিতরণ করতে চাই
|আজকে আবহাওয়া কেমন থাকবে
|বৃষ্টি হচ্ছে
|আকাশ মেঘলা
|ভুল নাম্বারে গেছে, সরি
|টাকা পাঠাইছেন কি
|কেমন আছেন
|মিটিং কখন
|স্কুল কবে খুলবে
"""

BANGLISH = """
W|khawar pani nai
W|khabar pani lagbe
W|bishuddho pani dorkar
W|pani khaite partesi na, kol dube gese
W|tubewell er pani nosto
W|pani nai khawar moto
W|botoler pani pathan
W|ek fota khawar pani o nai
W|pani bishuddho korar tablet lagbe
W|valo pani pacchi na khaoar jonno
W|khaoar pani sesh
W|baccha ra pipashay kadtese
F|khabar nai
F|khabar lagbe
F|shukna khabar pathan
F|chira muri gur lagbe
F|chal dal shesh
F|ghore chal nai
F|{X} din dhore na kheye achi
F|kal theke keu kichu khay nai
F|baccar dudh lagbe
F|ranna korar upay nai, shukno khabar den
F|khabarer onek kosto
F|vat o nai ghore
F|khawa dawa bondho
F|ajke sokal theke kisu khai nai
F|chaul lagbe
FW|khabar ar pani lagbe
FW|khabar pani kisui nai
FW|shukna khabar r khawar pani pathan
WF|pani r khabar duitai shesh
FM|khabar ar oshudh lagbe
WM|khawar pani ar saline dorkar
FWM|khabar pani oshudh kisu nai
FS|khabar ar thakar jayga dorkar
M|oshudh lagbe
M|osud sesh
M|saline dorkar
M|orsaline lagbe
M|daktar pathan
M|presharer oshudh paitesi na
M|ammur insulin shesh
M|medical team dorkar
M|napa ar saline pathaiyen
MI|diarrhea shuru hoise, saline lagbe
MI|baccar jor, oshudh nai
MI|abba osustho, daktar dekhano lagbe
MI|ekjoner pa kete gese, chikitsa dorkar
MI|shape katse, hospital nite hobe
I|onek er diarrhea
I|patla paykhana hocche shobar
I|baccar gaye onek jor
I|amar ma khub oshustho
I|dadi khub oshustho hoye porse
I|{X} joner cholera hoise
I|chulkani r jor e vugtese manush
I|gach pore ekjon ahoto
B|nouka lagbe
B|noka pathan
B|ekta nouka den bhai
B|speedboat dorkar
B|trolar pathan taratari
B|boat lagbe
B|amader uddhar koren
B|uddhar team pathan
B|amader ekhan theke niye jan
B|nouka chara upay nai, nouka chai
BT|panibondi hoye achi
BT|{H} poribar panibondi
BT|{H} ta poribar panibondi obosthay ache
BT|amra {N} jon atke achi
BT|{N} jon manush chad e atka porsi
BT|ghor theke ber hote partesi na
BT|chader upor uthe bose achi, namte pari na
BT|char dike pani, kothao jaite pari na
BT|briddho ma baba ghore atka
BT|school er dotolay atke achi
BT|rasta dube gese, ber howar poth nai
BT|gacher dal e boshe asi
BTD|amader bachan, atka porsi
BTD|tiner chale bose achi, ghor venge jacche
BTD|pani gola shoman, atke asi
BD|baccha srote vese gese
D|jan bachan
D|amader bachan
D|bachao
D|mara jabo amra
D|dube jacchi
D|amar vai panite vese gese, paitesi na
D|deyal dhoshe portese, vitore manush
D|nak porjonto pani, ar tikte parbo na
D|ekjon dube mara gese
S|thakar jayga nai
S|ashroy dorkar
S|tabu lagbe
S|tripol pathan
S|polithin dorkar
S|ghor venge gese, khola akasher niche achi
S|ashroy kendre jayga nai
S|matha gojar thai nai
S|rastar upor rat katacchi
S|badher upor thaktesi, chauni nai
S|kothay ashroy nibo, konta khola
SL|ghore pani, thakar upay nai
L|pani bartese
L|pani barche khub druto
L|ghore pani dhuke gese
L|komor shoman pani
L|hatu pani uthane
L|pani {X} foot
L|pani {X} fit uthse
L|rasta ghat shob dube gese
L|bonnar pani dhuktese
L|beribadh venge gese
L|nodir pani bipodshimar upore
L|shob tolay gese
L|dhaner jomi dube gese
L|macher gher vese gese
L|goru chagol niye bipode achi, uthane pani
L|bazar elaka plabito
L|{X} din dhore pani jome ache
L|bonna poristhiti kharap
|bhai help koren
|joruri
|urgent
|emergency
|taratari ashen
|please ashen
|allahr waste shahajjo koren
|khub bipode asi
|keu ashe nai ekhono
|ekhono kono tran pai nai
|current nai
|mobile er charge shesh
|phone diyen ei number e
|dadir boyos {X}
|{X} din hoye gelo
|duita choto baccha ache
|amar bou pregnant
|briddho manush ache shathe
|khabar ache
|khabar lagbe na
|khawar pani ache
|oshudh paisi
|chal dal paisi, dhonnobad
|nouka ache amader
|nouka lagbe na
|ashroy kendre achi, valo achi
|amra nirapode achi
|gotokal uddhar hoisi
|keu oshustho na
|keu atka nai
|pani neme gese
|pani kome gese, ekhon valo achi
|ekhane bonna hoy nai
|tran paisi
|shobai valo achi
|assalamu alaikum
|dhonnobad vai
|tran kobe diben
|list e nam tulte ki korte hobe
|ami volunteer, kaj korte chai
|amar kache nouka ache, karo lagle bolen
|amra khabar bitoron korte chai
|ajke weather kemon thakbe
|brishti hocche
|akash meghla
|vul number e gese, sorry
|taka pathaisen ki
|kemon achen
|meeting kokhon
|school kobe khulbe
"""

ENGLISH = """
W|no drinking water
W|we need clean water
W|drinking water is finished
W|tube well is under water, nothing to drink
W|please send water bottles
W|need water purification tablets
F|no food left
F|we need food
F|need dry food
F|please send rice and lentils
F|children have not eaten for {X} days
F|baby milk needed
F|we are starving
FW|need food and water
FW|no food or drinking water
FM|food and medicine needed
FWM|no food, water or medicine
FS|need food and a place to stay
M|need medicine
M|saline needed
M|please send a doctor
M|insulin has run out
M|need a medical team
MI|diarrhea is spreading, need saline
MI|my child has high fever, no medicine
MI|someone is injured and needs treatment
MI|snake bite, need antivenom
I|many people are sick
I|my mother is very ill
I|{X} people have fever
B|need a boat
B|please send a boat
B|send rescue team
B|rescue us
BT|we are trapped
BT|{N} people trapped on the roof
BT|{H} families stranded
BT|we cannot get out of the house
BT|stuck on the second floor
BT|road is gone, no way out
BTD|save us we are trapped, water is up to our neck
D|save our lives
D|we are drowning
D|my brother was swept away
D|the wall is collapsing with people inside
S|no place to stay
S|need shelter
S|need tents
S|please send tarpaulin
S|our house is destroyed, sleeping on the road
S|the shelter is full, nowhere to go
L|water is rising
L|water entered our house
L|water level is {X} feet
L|roads are under water
L|flood water everywhere
L|the embankment broke
L|crops are under water
|please help
|urgent
|help us
|sos
|please come fast
|nobody came yet
|no electricity
|my phone is dying
|grandmother is {X} years old
|it has been {X} days
|we have food
|we do not need food
|we have enough water
|we already got medicine
|no boat needed
|we are safe
|everyone is fine
|nobody is sick
|we were rescued yesterday
|the water has gone down
|no flood here
|got the relief, thank you
|when will relief come
|how do i register
|i want to volunteer
|i have a boat if anyone needs it
|we want to donate food
|how is the weather today
|it is raining
|wrong number sorry
|when is the meeting
|hello
"""

# Statements of a headcount alone, and ways of naming the place.
COUNTS = {
    "bangla": ["{H} পরিবার", "{H}টি পরিবার", "{H}টা পরিবার আছে", "আমরা {H} পরিবার", "প্রায় {H} পরিবার", "{H} ঘর মানুষ",
               "{H}টা ঘর", "{N} জন", "{N} জন মানুষ", "আমরা {N} জন", "মোট {N} জন আছি", "{N} জন লোক", "প্রায় {N}জন মানুষ",
               "{H} পরিবারের {N} জন", "পরিবারে {N} জন"],
    "banglish": ["{H} poribar", "{H} ta poribar", "{H}ti poribar ache", "amra {H} poribar", "pray {H} poribar", "{H} family",
                 "{H} families", "{H} ghor", "{H}ta ghor", "{H} ghar", "{N} jon", "{N} jon manush", "amra {N} jon", "mot {N} jon achi",
                 "{N}jon lok", "{H} ta paribar", "{H} paribar", "{H} ta pariwar", "{N} jan", "{N} jan manush", "{H} gharer manush", "{H} ta bari", "{H} poribarer {N} jon", "amar poribare {N} jon", "{N} ta manush"],
    "english": ["{H} families", "{H} households", "about {H} families", "{H} family", "{H} homes", "{N} people", "{N} persons",
                "we are {N} people", "{N} of us", "total {N} people", "{H} families, {N} people"],
}
PLACES = {
    "bangla": ["{P}", "{P}", "{P} থেকে বলছি", "{P}তে", "{P} এলাকায়", "{P} উপজেলা", "{P} ইউনিয়ন", "{P} বাজারের পাশে", "আমরা {P} আছি",
               "{P} এর অবস্থা খারাপ", "{P} হাই স্কুলের কাছে", "গ্রাম পূর্ব পাড়া, {P}", "{P}, {P2}", "{P} ইউনিয়ন, {P2}", "জেলা {P2}, উপজেলা {P}"],
    "banglish": ["{P}", "{P}", "{P} theke bolchi", "{P} te", "{P} e", "{P} elakay", "{P} upazila", "{P} union", "{P} bazar er pashe",
                 "amra {P} achi", "{P} er obostha kharap", "{P} high school er kache", "purbo para gram, {P}", "{P}, {P2}",
                 "{P} union, {P2}", "{P2} er {P}", "{P} thana"],
    "english": ["{P}", "in {P}", "at {P}", "from {P}", "{P} area", "{P} upazila", "near {P} bazar", "{P} union, {P2}", "{P}, {P2}",
                "we are in {P}", "this is {P}"],
}
# Places without a name: the model must not mark these.
UNNAMED = {
    "bangla": ["আমাদের গ্রামে", "এখানে", "আমাদের এলাকায়", "স্কুলের পাশে", "নদীর পাড়ে", "বাজারের কাছে", "মসজিদের সামনে"],
    "banglish": ["amader grame", "ekhane", "amader elakay", "school er pashe", "nodir pare", "bazar er kache", "mosjid er samne"],
    "english": ["in our village", "here", "in our area", "near the school", "by the river", "near the market"],
}

NUMBER_WORDS = {
    2: ["দুই", "দুইটা", "dui", "two"], 3: ["তিন", "tin", "three"], 4: ["চার", "char", "four"], 5: ["পাঁচ", "pach", "panch", "five"],
    6: ["ছয়", "choy", "six"], 7: ["সাত", "shat", "sat", "seven"], 8: ["আট", "aat", "eight"], 9: ["নয়", "noy", "nine"],
    10: ["দশ", "dosh", "dos", "ten"], 12: ["বারো", "baro", "twelve"], 15: ["পনেরো", "ponero", "fifteen"], 20: ["বিশ", "bish", "twenty"],
    25: ["পঁচিশ", "pochish", "twenty five"], 30: ["ত্রিশ", "trish", "tirish", "thirty"], 40: ["চল্লিশ", "chollish", "forty"],
    50: ["পঞ্চাশ", "ponchash", "fifty"], 60: ["ষাট", "shaat", "sixty"], 100: ["একশ", "একশো", "eksho", "ek sho", "hundred", "one hundred"],
    200: ["দুইশ", "দুইশো", "duisho", "dui sho", "two hundred"], 300: ["তিনশ", "তিনশো", "tinsho", "three hundred"],
    500: ["পাঁচশ", "পাঁচশো", "pachsho", "panchsho", "five hundred"], 1000: ["এক হাজার", "ek hajar", "one thousand"],
}


def bank(text: str) -> dict:
    """{flags: [phrases]} for one of the phrase lists above."""
    out: dict = {}
    for line in text.strip().splitlines():
        flags, phrase = line.split("|", 1)
        out.setdefault("".join(sorted(flags)), []).append(phrase)
    return out


BANKS = {"bangla": bank(BANGLA), "banglish": bank(BANGLISH), "english": bank(ENGLISH)}
