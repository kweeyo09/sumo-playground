# Bangkok's broken sidewalks set the build order

Of your three ideas, the traffic-simulation city model (idea 1) has the best evidence. It has a buyer and a technical pipeline that already works. The sensor set for blind people (idea 2) has the clearest evidence of need but the weakest evidence that people can pay for it or will keep using it. Drones for "real-time" Gaussian splatting (idea 3) don't hold up at city scale, on technical grounds or under Thai aviation rules. Treat drones as a way to capture data for idea 1, not as a product of their own.

**Build first:** one Bangkok intersection and its footpaths. Simulate traffic in free SUMO, show it over a Gaussian splat in Cesium for Unreal, and check it against a site Thai engineers have already modelled in PTV VISSIM.

**The urban problems are real and measurable:**
- **Traffic:** Bangkok was the **3rd most congested city in the world in TomTom's 2025 index**: a 67.9% congestion level and 115 hours lost per driver ([Seasia](https://seasia.co/2026/04/19/the-most-congested-cities-in-southeast-asia-in-2025)).
- **Road deaths:** Thailand recorded **17,447 road deaths in 2024**, about 80% of them motorcycle-related ([The Star](https://www.thestar.com.my/aseanplus/aseanplus-news/2025/06/04/over-14000-people-killed-in-motorcycle-accidents-in-thailand-last-year-bikers-urged-to-wear-crash-helmets)).
- **Complaints:** roads and footpaths made up **about 48% of the 588,842 complaints** that residents filed on Bangkok's Traffy Fondue app in its first two years ([Bangkok Post](https://www.bangkokpost.com/thailand/general/2819626/traffic-woes-top-traffy-fondue-app)).

**The state is moving toward the same tools.** A national digital twin with traffic "what-if" scenarios is part of the **2028–2032 National Geoinformatics Action Plan**. The digital economy agency (depa) aims for **105 certified smart-city areas by 2027, up from 37** in Nov 2025 ([Pattaya Mail](https://www.pattayamail.com/thailandnews/thailand-builds-digital-twin-to-predict-floods-traffic-and-urban-risks-561806); [The Nation](https://www.nationthailand.com/sustaination/40057822)).

**Services for blind people are thin and run mostly by NGOs.** In June 2024, **177,999 people** were registered with a visual disability. The monthly disability allowance is 800 baht. **77% bought their own canes**, **34.8% never had orientation and mobility (O&M) training**, and electronic aids were about **3% of the travel aids people mentioned**.

**Limits of the evidence:**
- I could verify only three first-person accounts: two Substack essays and a wheelchair user's blog.
- I couldn't search Reddit, Pantip, Threads or X effectively, so residents' own voices are under-represented here.

The evidence on the three ideas, side by side:

| Idea | Strongest supporting figure | Strongest challenging figure | Evidence verdict |
|---|---|---|---|
| 1. VISSIM/SUMO + Blender + Gaussian splatting city model | National digital twin with traffic what-ifs in 2028–2032 plan (Aug 2026); VISSIM already used on Bangkok sites (2017, 2024); a published SUMO→Unreal Engine 5 (UE5) city model rated 4.71/5 for realism by 20 users (2026) | Splats carry no road or lane data; Vissim is priced by quote only; a 2023 Chula thesis found Thai digital-twin take-up "early stage" (cost, skills, regulation) | **Strongest overall: demand plus a proven pipeline.** Build first, at one site |
| 2. Sensor set for blind people | 84,095 footpath complaints (2022–24); ~2,490 sidewalk injuries/yr; tactile paving blocked by new bus shelters at 5 sites (Feb 2025); 80% of blind survey respondents travel alone | Smart canes were 2.14% of travel-aid mentions (2021); 800-baht monthly allowance vs a US$850 smart cane; ~29% abandonment of assistive tech (1993 benchmark); Sunu Band discontinued; OrCam pivoted to hearing aids | **Strongest need, weakest market.** Build as a co-designed research prototype with the Thailand Association of the Blind (TAB), not as a product |
| 3. Drones for splatting and real-time models | DJI Matrice 4E (£3,940) reaches ~1.6 cm ground sampling distance (GSD) and 3–5 cm 3D accuracy; Cesium streams city-scale splats (Apr 2026) | Real-time splatting on the drone itself shown only at room scale; per-flight approval 3 days ahead from the Civil Aviation Authority of Thailand (CAAT); flying over urban areas banned without authorisation; a 24 GB GPU runs out of memory at ~11M splats | **Weakest as a product.** Use it as a capture input for idea 1, through a licensed operator |

## Bangkok loses 115 hours per driver a year, but footpaths generate the complaints

A civil engineer working in Bangkok sees two faces of the city's problems. The headline metrics — congestion rankings, road deaths, flood exposure — are large, slow, and mostly beyond what one designer can change. The complaint data is local, high-volume and fixable. It points at the last 50 metres: the pavement, the crossing, the streetlight. The tables below set out both, and every figure carries a year and source.

### Congestion "rose" from 161st to 3rd because TomTom changed its yardstick

| City | TomTom 2025 data year (pub. 2026) | TomTom 2024 data year (pub. Jan 2025) | Source |
|---|---|---|---|
| Bangkok | **Rank 3 globally**; congestion 67.9% (+1.3 pp y/y); avg speed 26.1 km/h; **115 h lost/yr** | Rank 161; 21.51 min per 10 km | [Seasia 2026](https://seasia.co/2026/04/19/the-most-congested-cities-in-southeast-asia-in-2025); [Nation 2025](https://www.nationthailand.com/news/general/40045130) |
| Hat Yai | Rank 16 in table (text says 7th: **conflict**); 55.2%; 14.4 km/h; 118 h lost | Thailand's slowest: 24.12 min per 10 km (global 102) | same |
| Chiang Mai | — | 23.31 min per 10 km (global 116) | [Nation 2025](https://www.nationthailand.com/news/general/40045130) |
| Khon Kaen | — | 22.19 min per 10 km (global 145) | same |
| Nakhon Ratchasima | — | 20.57 min per 10 km (global 184) | same |
| Bangkok, 2019 (older) | Ranked 11th; residents lost 8 days 14 hours to rush-hour traffic | — | [SCMP](https://www.scmp.com/news/china/science/article/3202665/chinese-and-thai-researchers-work-together-solve-traffic-woes) |

Do not present the jump from 161st to 3rd as worsening traffic. TomTom moved from ranking by time per 10 km to ranking by congestion level. On a like-for-like basis, Bangkok's congestion rose only **1.3 percentage points** in a year. The 2024 edition held the more useful finding: **Hat Yai, Chiang Mai and Khon Kaen were all slower per 10 km than Bangkok**. Secondary cities are where the traffic problem is growing, and they have far less rail ([Nation Thailand](https://www.nationthailand.com/news/general/40045130)).

The number of vehicles keeps growing. Thailand had **45,376,703 registered vehicles at 30 Sep 2025**. In September 2025, **72.33% of the 191,195 new registrations were motorcycles**, and 13.16% were electrified vehicles, hybrids included (BEV 11,907, HEV 11,629, PHEV 1,355) ([Nation Thailand](https://www.nationthailand.com/news/general/40058269)). The often-quoted "11–12 million vehicles in Bangkok" was **not verified**. Don't use it until it is checked against the Department of Land Transport (DLT) statistics portal.

### Rail carries 1.43 million trips a day, and 80% ride just two lines

| Line | Length (km) | 2025 passenger-trips | Share (derived) |
|---|---|---|---|
| BTS Green (Sukhumvit + Silom) | not cleanly extracted (55.80 and 14 appear) | 261,364,984 | 50.2% |
| MRT Blue | 47 | 154,834,153 | 29.7% |
| MRT Purple | 23 | 24,777,906 | 4.8% |
| Airport Rail Link | 28.70 | 24,501,757 | 4.7% |
| MRT Pink (monorail) | 37.50 | 22,520,891 | 4.3% |
| MRT Yellow (monorail) | 30.40 | 16,534,043 | 3.2% |
| SRT Red | 41.56 | 13,235,122 | 2.5% |
| Gold (automated people mover) | 1.88 | 2,723,058 | 0.5% |
| **Total** | **~280 km (unverified)** | **520,491,914 (~1.43m/day)** | 100% |

Source: [Department of Rail Transport, Rail Infrastructure Report 2025, published Mar 2026](https://www.drt.go.th/wp-content/uploads/2026/03/Rail-Infrastructure-Report-2025-EN.pdf). The PDF didn't pair line labels with ridership cleanly. The values were matched in order, and they add up exactly to the stated total.

The 20-baht flat fare is the natural experiment worth knowing. It started on **16 Oct 2023** on the Purple and Red lines, the two least-used lines, and ridership jumped **86% on the first weekday** to 94,446 ([Thaiger](https://thethaiger.com/news/national/bangkoks-electric-train-flat-fare-drops-to-20-baht-ridership-soars-by-90)). By Sept 2025, Purple carried 81,000–88,000 and Red 41,000–45,000 riders per weekday. Then the new government **ended the policy on 30 Sep 2025** ([Nation Thailand](https://www.nationthailand.com/news/policy/40055764)).

Even with the cheap fare, the two lines together carried just **7.3% of all 2025 rail trips** (my calculation). The four newer lines (Purple, Pink, Yellow, Red) carried 14.8% together. To an engineer, that says fare is not the main constraint. Catchment, feeder buses and the walk to the station are.

Buses fill that gap badly. The state bus operator, BMTA, runs **2,883 buses, 1,520 of them without air-conditioning**, for **500,000–600,000 passengers a day**. Its costs top **THB 8.8bn a year** against an **THB 885m subsidy**. The first 500 of 1,520 leased e-buses are due from Sept 2026 ([MGR Online](https://mgronline.com/business/detail/9680000092345)).

### Road deaths run at about 48 a day, four in five on motorcycles

| Metric | Value | Year | Source |
|---|---|---|---|
| Road death rate (WHO estimate) | **25.4 per 100,000**; 9th worst of 175 countries | 2021 data (GSRRS 2023) | [WHO Thailand](https://www.who.int/thailand/our-work/road-safety) |
| Deaths (WHO estimate) | 18,218; 83.8% motorcyclists; age 15–29 most affected | 2021 | same |
| Deaths (official count from the Department of Disease Control, DDC, merging 3 agencies' data) | **17,447**, of which 14,144 motorcycle-related (~81%) | 2024 | [The Star / The Nation](https://www.thestar.com.my/aseanplus/aseanplus-news/2025/06/04/over-14000-people-killed-in-motorcycle-accidents-in-thailand-last-year-bikers-urged-to-wear-crash-helmets) |
| Hospitalised motorcyclists without helmets | 84% | 2020–2024 | same |
| Economic cost (TDRI) | THB 531,058m = **3.06% of GDP** | 2022 | [WHO Thailand](https://www.who.int/thailand/our-work/road-safety) |
| National target | 12 per 100,000 by 2027 | — | same |
| Vehicles not stopping at zebra crossings (12 Bangkok sites) | **89%**: motorcycles 92% (n=6,449), cars 86% (n=7,619), public vehicles 80% (n=285) | Feb 2022 | [Thaiger](https://thethaiger.com/news/national/in-bangkok-almost-90-of-cars-motorbikes-public-vehicles-still-dont-stop-at-zebra-crossings) |
| Sidewalk injuries | ~2,490/yr nationwide, >830 in Bangkok; mostly caused by motorcyclists riding on the pavement | May 2024 | [Asia News Network](https://asianews.network/?p=145804) |

The WHO and DDC counts use different methods and years, so **don't read them as a trend**. Halving the death rate by 2027 isn't credible on these numbers.

The zebra-crossing figure stands out. At the crossing where an eye doctor was killed in January 2022, **94% of vehicles still did not stop** afterwards. Officials raised the maximum fine from 1,000 to 4,000 baht and promised lights and cameras at 100 crossings ([Thaiger](https://thethaiger.com/news/national/in-bangkok-almost-90-of-cars-motorbikes-public-vehicles-still-dont-stop-at-zebra-crossings)). This is also the environment a blind pedestrian has to cross.

### Flood, subsidence and haze are slow crises with hard numbers

| Flood / subsidence metric | Value | Date | Source |
|---|---|---|---|
| Land subsidence | ~1 cm/yr | Sep 2025 | [Nation Thailand](https://www.nationthailand.com/news/general/40055085) |
| Elevation / local sea-level rise | ~1 m above mean sea level / 3–5 mm per yr | Sep 2025 | same |
| Drainage design capacity vs extreme rain | **60 mm/hr** vs days above 100 mm | Sep 2025 | same |
| Eastern retention land | **92,000 → 34,000 rai** (−63%) | Sep 2025 | same |
| Retention sites ("monkey cheeks") | 38 sites, 13,712,305 m³; target 45 sites, >14m m³ by 2027 | Oct 2026 | [Nation Thailand](https://www.nationthailand.com/news/40071950) |
| Drainage network | 7 large tunnels + 6 planned; >2,000 canals | Oct 2026 | same |
| Flood programme | ≥ THB 100bn over 5–7 years | Oct 2026 | same |
| BMA Drainage & Sewerage Dept budget | THB 7.08bn | FY2025 | [Nation Thailand](https://www.nationthailand.com/news/policy/40041449) |
| 2011 flood damage and losses (historical) | **THB 1.43 trillion (~US$46.5bn)**; >13m affected; >680 deaths; 66 provinces | 2011–12 | [PreventionWeb / World Bank–RTG](https://preventionweb.net/quick/69697) |
| 2011 manufacturing share (preliminary) | THB 1,007bn of 1,425bn (~71%) | Dec 2011 | [World Bank](https://www.worldbank.org/en/news/feature/2011/12/13/world-bank-supports-thailands-post-floods-recovery-effort) |

Subsidence plus sea-level rise gives a relative rise of about **13–15 mm a year**. That is roughly 1.3–1.5 m per century, before any acceleration (my calculation). The "underwater by 2030" headlines are not engineering.

| Air-quality metric | Value | Date | Source |
|---|---|---|---|
| Thailand annual PM2.5 | **19.8 µg/m³** (~4× WHO guideline of 5); 45th of 138 countries | 2024 | [Greenpeace Thailand on IQAir](https://www.greenpeace.org/thailand/press/54877/air-pollution-iqair-report-2024/) |
| Bangkok / Chiang Mai annual PM2.5 | 18.9 / **26.4 µg/m³**; Chiang Mai peaks 71.6 (Mar) and 76.8 (Apr) | 2024 | same |
| Other cities | Mae Rim 25.2; Khon Kaen 23.7; Nakhon Ratchasima 21.5; Hat Yai 14.3 | 2024 | same |
| Deaths attributed to PM2.5 | **>50,000**; ~10m people sought treatment | 2023 | [Lowy Interpreter](https://www.lowyinstitute.org/the-interpreter/hazy-future-thailand-s-clean-air-bill) |
| Bangkok days above the Thai 24-hour standard (37.5 µg/m³) | 12 days (2026 season to early Feb) vs 22 (same window 2025) | Feb 2026 | [Pattaya Mail / TNA](https://www.pattayamail.com/thailandnews/bangkok-sees-sharp-drop-in-pm2-5-pollution-as-air-quality-improves-across-the-capital-534741) |
| National fire hotspots (VIIRS satellite) | **64,689** in 1–16 Apr 2026; daily peak 5,384 | Apr 2026 | [Nation Thailand](https://www.nationthailand.com/news/general/40065213) |

The Clean Air Bill is **still not law** as of the latest source (May 2026). The House passed it on 21 Oct 2025 (reported as 308 or 309 votes). It stalled in the Senate when parliament was dissolved in December 2025, and the new parliament voted to revive it on 15 May 2026 ([The Star](https://www.thestar.com.my/aseanplus/aseanplus-news/2026/05/15/thai-lawmakers-vote-to-revive-clean-air-bill); [Lowy](https://www.lowyinstitute.org/the-interpreter/hazy-future-thailand-s-clean-air-bill)).

### Green space, waste, budgets and a tower that should not have fallen

| Metric | Value | Date | Source |
|---|---|---|---|
| Green space per person | **7.6 m²** vs WHO benchmark of 9 m² (year and method not stated) | c. 2025 | [SEI](https://www.sei.org/features/nature-within-reach-can-pocket-parks-bridge-bangkoks-green-gap/) |
| Tree canopy | 8.6% (vs NYC 20.9%, Beijing 24%) | 2013 (older) | [Mongabay](https://news.mongabay.com/2025/06/as-tree-planting-gathers-pace-in-bangkok-urban-green-spaces-still-under-threat/) |
| Tree cover loss | −10.5% citywide; >20% in larger woodlands | 2018–2022 | same |
| Bangkok waste | ~10,000 t/day | c. 2025 | [Thailand.go.th](https://www.thailand.go.th/issue-focus-detail/-bangkok-turn-plastic-waste-into-eco-chairs-advancing-the-no-mixed-waste-city-model?hl=en) |
| BMA budget | THB 90.77bn (FY2025); THB 93bn draft (FY2027) | Sep 2024 / Aug 2026 | [Nation](https://www.nationthailand.com/news/policy/40041449); [PR Bangkok](https://pr-bangkok.com/?p=635318) |
| Phuket reservoirs | 52% (~12m m³), enough only until late June without rain | Mar 2026 | [Nation Thailand](https://www.nationthailand.com/news/general/40064201) |
| Pattaya waste | ~590 t/day; THB 421.08m annual contract (≈THB 1,955/t, derived) | Aug 2026 | [Pattaya Mail](https://www.pattayamail.com/news/pattaya-approves-266-million-baht-from-reserves-to-keep-590-tons-of-daily-waste-moving-561615) |
| State Audit Office (SAO) tower collapse | 33 storeys, THB 2.136bn contract, **96 dead**; cause: design and construction flaws in the elevator and stairwell shear walls; 23 charged | 28 Mar 2025 | [Wikipedia](https://en.wikipedia.org/wiki/Collapse_of_Thailand_State_Audit_Office_building); [SCMP](https://www.scmp.com/news/asia/southeast-asia/article/3316387/quake-hit-bangkok-tower-collapse-blamed-build-design-failures) |

The SAO tower is the case every Thai structural engineer now carries around. It was the only Bangkok high-rise to collapse completely, about 1,000 km from a Mw 7.7 epicentre, and investigators blamed the design and the construction, not the materials ([SCMP](https://www.scmp.com/news/asia/southeast-asia/article/3316387/quake-hit-bangkok-tower-collapse-blamed-build-design-failures)). The lesson for any digital-twin pitch is that Thailand's binding constraint is often **review, inspection and accountability, not a lack of models**.

The FY2027 BMA revenue lines (23 + 70 + 29 = THB 122bn) **don't reconcile** with the THB 93bn total. Treat that breakdown with care.

### Residents file roughly 800 Traffy reports a day, and roads lead

| Traffy Fondue category (Jun 2022–Jun 2024) | Complaints | Share |
|---|---|---|
| Roads | 201,355 | 34.2% |
| Footpaths | 84,095 | 14.3% |
| Safety | 61,044 | 10.4% |
| Street lights | 57,162 | 9.7% |
| Sanitation | 52,225 | 8.9% |
| **Total / addressed** | **588,842 / 465,291 (79%)** | — |

Source: [Bangkok Post](https://www.bangkokpost.com/thailand/general/2819626/traffic-woes-top-traffy-fondue-app); totals confirmed by [Pattaya Mail](https://www.pattayamail.com/thailandnews/bangkoks-traffy-fondue-online-platform-resolves-79-of-complaints-in-two-years-464385). Shares are calculated against the total.

Year two (345,975 complaints) was about 1.5 times year one. The BMA says fix times fell from about a month to about 2 days, with user satisfaction of 4.11/5 ([Bangkok Post](https://www.bangkokpost.com/thailand/general/2819626/traffic-woes-top-traffy-fondue-app)). By May 2025, Bangkok had logged **over 865,000 reports, with 700,000+ resolved**. Nationally there were **1.37 million reports at a claimed 77% resolution rate**, across 17,000+ organisations ([Wikipedia](https://en.wikipedia.org/wiki/Traffy_Fondue)).

All resolution rates are **self-reported, and "addressed" may include tickets that were only forwarded or closed**. Even so, the volume — about 807 a day in the first two years — is the best evidence available of where everyday service failure sits: on the street surface.

### What residents write: three verified accounts, and a search that failed

| Account | Date | Complaint | Source |
|---|---|---|---|
| Chris Arnade, "Walking Bangkok" (urbanist walking cities) | 22 Oct 2024 | "Not a pleasant city to walk in, at all": heat (nearly passed out twice), heaved sidewalks, sois used by mopeds and tuk-tuks as shortcuts, vendors everywhere, polluted canals | [Substack](https://walkingtheworld.substack.com/p/walking-bangkok) |
| Tyagarajan S, "Dummies guide to walking in Bangkok" (resident) | c. 4 Mar 2025 | Cracked tiles, holes full of stagnant water, lampposts and trees in the path, vanishing sidewalks, food carts with boiling oil, near-misses at crossings | [Substack](https://tyagarajan.substack.com/p/dummies-guide-to-walking-in-bangkok) |
| John Morris, power-wheelchair user | 2016, updated Feb 2025 | No curb ramps at some Sukhumvit intersections; 3–12 inch curbs push him into the road; pavements "often old, deteriorating and cracked" | [WheelchairTravel.org](https://wheelchairtravel.org/bangkok/sidewalks) |

The gap is a significant one. **No Reddit, Pantip, Threads or X post could be verified**:
- **Reddit:** site-restricted searches returned news sites.
- **Pantip:** Thai queries returned only profile pages, with no thread content.
- **Threads:** searches returned no threads.net URLs at all.
- **X:** two archived threads by blogger Richard Barrow surfaced, but were not checked ([threadreaderapp](https://threadreaderapp.com/thread/1447786673387888640)).

No first-person post by a blind Thai resident was found. The three accounts above match the Traffy data closely (footpaths, motorbikes, crossings), but **three accounts are a small sample**. The voices most relevant to idea 2 are probably in Thai-language Facebook groups and Pantip threads that this research couldn't reach.

## Thai engineering schools run VISSIM on Bangkok roads; SUMO and splatting are absent from the record

Thai universities' traffic research is applied and built around PTV VISSIM. I found **no Thai paper using SUMO on Bangkok**. University sites blocked fetches (Chulalongkorn's returned a bot-protection page), so I couldn't confirm course catalogues, enrolments or lab funding. Read this section as a partial evidence base.

| Institution | Unit | Output | Tool | Year | Source |
|---|---|---|---|---|---|
| KMITL (journal) | *Ladkrabang Engineering Journal* 34(1) | Bangkok CBD model: 12 intersections at peak, calibrated on counts, queues and delay; tests closures and signal retiming | **PTV VISSIM** | 2017 | [ThaiJO](https://ph01.tci-thaijo.org/index.php/lej/article/view/241400) |
| KMUTNB | Dept. of Civil Engineering | U-turn redesign, Charan Sanit Wong Rd (Bang O) | **VISSIM 2023 + SSAM** (surrogate safety, time-to-collision) | 2024 | [Eng. & Tech. Horizons 41(1)](https://ph01.tci-thaijo.org/index.php/lej/article/download/254205/171970) |
| Chulalongkorn | School of Integrated Innovation (Prof. Agachai Sumalee) | Congestion modelling with Wuhan, Guangzhou, Shenzhen partners | Network modelling, real-time computing | c. 2022 | [SCMP](https://www.scmp.com/news/china/science/article/3202665/chinese-and-thai-researchers-work-together-solve-traffic-woes) |
| Chulalongkorn | Faculty of Architecture, Dept. of Housing | Master's thesis: digital twins in Thai office real estate | Digital twin / BIM–IoT maturity | 2023 | [Chula ETD](https://digital.car.chula.ac.th/chulaetd/12608) |
| Chulalongkorn | Social Research Institute (CUSRI) | Survey of 313 blind TAB members on travel aids (Pukkaew) | Survey | 2023 (data 2021) | [CUSRI](https://cusri.chula.ac.th/wp-content/uploads/2023/12/The-use-of-Travel-Assistive-Technology.pdf) |
| AIT | College of Engineering & Technology | Remote Sensing & GIS MEng/MSc/DEng/PhD (WebGIS, big spatial data, mobile mapping) | RS/GIS | current listing | [GISphere](https://gisphere.github.io/pages/asia/thailand.html) |
| CMKL University | AI Innovation | PathSense camera wearable for blind users (cloud AI, image every 2 s) | Camera + cloud AI | Mar 2025 | [CMKL](https://aii.cmkl.ac.th/articles/2025-pathsense) |
| Various (ThaiJO, NRCT invention expo IPITEx, KMUTNB, Thai petty patent) | — | Ultrasonic smart canes; a cane that reports location via LINE | Ultrasonic, GPS | various | [ThaiJO](https://he01.tci-thaijo.org/index.php/bulletinAMS/article/view/255459); [IPITEx](https://ipitex.nrct.go.th/index.php/international/project_detail/0901002755); [Google Patents](https://patents.google.com/patent/TH13633C3/th) |

The KMUTNB study shows what Thai VISSIM work produces. Of the four layouts tested, the best one lengthened the storage lane and limited the U-turn to motorcycles. It cut average delay by **12% toward Rama VII and 31% toward Pinklao**, and conflicts fell to **1,075/hr, against 1,433 in the base case and 3,777 with a signalised U-turn** ([KMUTNB](https://ph01.tci-thaijo.org/index.php/lej/article/download/254205/171970)). The paper's conclusion states 10% instead of 12% for Rama VII, which conflicts with its own table. These are exactly the outputs a creative technologist can make legible: a 31% delay cut and a 3.5-fold difference in conflicts are numbers a district office will act on only once it can *see* them.

The Chula thesis is the counterweight. Digital-twin adoption in Thai construction is at an **early stage**, held back by high cost, a shortage of experts, inadequate regulation and weak demand from owners and government ([Chula ETD](https://digital.car.chula.ac.th/chulaetd/12608)).

The smart-city pipeline outside academia shows where demand is heading:

| Programme | Figure | Date | Source |
|---|---|---|---|
| depa certified smart-city areas | **37 in 25 provinces**; 173 promotion zones; 43 certified at Smart City Expo 2025 | Nov 2025 | [The Nation](https://www.nationthailand.com/sustaination/40057822) |
| Target | **105 areas by 2027** (≈2.8× in two years) | Nov 2025 | same |
| Investment across smart-city areas | > THB 11.9bn | Nov 2025 | same |
| 5G ambulances | 40 ambulances, 17 hospitals, 11 provinces | Nov 2025 | same |
| National Digital Twin | In the 2028–2032 National Geoinformatics Action Plan; "One Map" base, AI analytics, national simulation models; flood, drought, **traffic impact of new infrastructure**; no budget named | Aug 2026 | [Pattaya Mail / NNT](https://www.pattayamail.com/thailandnews/thailand-builds-digital-twin-to-predict-floods-traffic-and-urban-risks-561806) |
| GISTDA Pattaya twin (GISTDA is Thailand's space and geo-informatics agency) | Satellite basemap + 3D twin for drainage bottlenecks, pollutant dispersion, virtual traffic-signal tests, CCTV and streetlight blind spots; memorandum of understanding (MOU) expected | Jan 2026 | [The Nation](https://www.nationthailand.com/news/general/40061345) |
| Foreign technology rule | Thailand Digital Catalogue requires testing and certification before registration | Nov 2025 | [The Nation](https://www.nationthailand.com/sustaination/40057822) |

Not covered: KMUTT, Mahidol, Thammasat, Kasetsart, Chiang Mai and Khon Kaen universities. I also found no university course on universal design, drone photogrammetry or ITS.

## Ports and data centres advance while flagship rail links stall

Thailand is strengthening its links to global markets on three fronts: sea freight through Laem Chabang, a rail corridor north to Laos and China, and digital infrastructure financed by record investment. The projects that move are the ones with clear finance. The ones that stall are big, speculative rail and land-bridge schemes.

| Logistics Performance Index (LPI) 2023 component | Rank (of 139) | Score |
|---|---|---|
| **Overall** | **34** (32nd in 2018) | 3.5 |
| International shipments | 22 | 3.5 |
| Infrastructure | 25 | 3.7 |
| Customs | 31 | 3.3 |
| Tracking & tracing | 34 | 3.6 |
| Logistics competence | 38 | 3.5 |
| **Timeliness** | **46** (weakest) | 3.5 |

Source: [World Bank LPI](https://lpi.worldbank.org/international/global); 2018 rank via [Nation Thailand](https://www.nationthailand.com/thailand/economy/40029943). The LPI method changed in 2023, so compare across years cautiously.

| Project | Key figures | Status | Source |
|---|---|---|---|
| Laem Chabang Port Phase 3 | **THB 110.9bn** (44% public, 56% private); **+7m TEU/yr** (11 → 18m); terminal F1 opens 2027, F2 2031 | Reclamation 82.74%, buildings 4.75% (31 Oct 2025) | [EECO](https://eeco.or.th/en/laem-chabang-port-phase-3) |
| Laem Chabang today | 9.4m TEU; 16th in world; rail share of hinterland traffic **7%, target 30%** | per EECO page | same |
| National logistics-cost goal | 14% → 12% of GDP (~THB 250bn saving) | — | same |
| High-speed rail linking 3 airports (Eastern Economic Corridor, EEC) | 250 km/h design; 160 km/h redesign considered; lenders declined; concessionaire notified intent to terminate | Oct 2026 | [The Nation](https://www.nationthailand.com/business/economy/40072763) |
| Thai–China HSR Phase 1 (Bangkok–Korat) | 250.77 km; **55.98% actual vs 90.49% planned** (34.5-pt lag); target 2030 | Aug 2026 | [The Nation](https://www.nationthailand.com/news/policy/40070143) |
| Thai–China HSR Phase 2 (Korat–Nong Khai) | 357.12 km; **THB 341.35bn**; tender 2027; service 2033 | Nov 2026 | [The Nation](https://www.nationthailand.com/news/general/40073101) |
| Khon Kaen–Nong Khai double track | 167 km; THB 28.68bn; 2028 | Nov 2026 | same |
| Thanon Chira–Ubon double track | 308 km; THB 44.01bn; opens 2032 | Aug 2026 | [The Star](https://www.thestar.com.my/business/business-news/2026/08/11/double-track-rail-push-to-support-thailands-economy) |
| Land Bridge (Chumphon–Ranong) | ~THB 1tn; FIRR cut from 8% to 4.8% | **Recommended for termination**, 27 Jul 2026 | [The Star](https://www.thestar.com.my/business/business-news/2026/07/27/thailand-to-scrap-us30bil-landbridge-project) |
| BOI applications 2025 (BOI is the Board of Investment) | **THB 1.876tn** (+67%), 3,370 projects; FDI THB 1.36tn | Jan 2026 | [The Nation](https://www.nationthailand.com/business/investment/40061707) |
| Digital / data centres in BOI 2025 | **THB 746.2bn, 151 projects** (~40% of total, derived) | Jan 2026 | same |
| AWS, Google, Microsoft data-centre pledges | THB 300bn (US$8.46bn) combined | undated, likely 2024 | [DCD](https://datacenterdynamics.com/en/news/aws-microsoft-and-google-to-invest-85bn-in-thailand-data-centers-report) |

The engineering pattern is clear: delivery is the constraint, not ambition. The Thai–China HSR is **34.5 points behind plan**, and a Nov 2026 article already describes it as "about 50% complete" with operation "within five years" — around 2031, **conflicting** with the 2030 target ([The Nation](https://www.nationthailand.com/news/general/40073101)). EECO gives 2027 for Laem Chabang F1, but another EECO quote puts full Phase 3 operation "in about four years" ([The Nation](https://www.nationthailand.com/business/economy/40072763)).

Timeliness, ranked 46th, is the weakest LPI score. Rail moves only 7% of Laem Chabang's inland freight. Together these point to the gap Thailand most needs to close: the link from port to inland destinations. The top FDI sources in 2025 were Singapore (THB 547.3bn), Hong Kong (245.3bn) and China (172.1bn) ([The Nation](https://www.nationthailand.com/business/investment/40061707)).

For a creative technologist, the data-centre boom matters more than the rail lines. GPU-heavy splat training and city-scale streaming will soon have local cloud capacity to run on.

## 178,000 registered blind Thais navigate with canes they buy themselves

Services for blind and visually impaired people in Thailand are **weak and fragmented**. The NGO network is real: TAB, regional associations and the Christian Foundation for the Blind. The policy framework exists: a 1:100 employment quota and a monthly allowance. But public funding for devices, training and accessible streets falls well short. My assessment is that Thailand provides **minimum income support and NGO-led skills training, but little state-funded mobility support**.

### The registry counts 178,000, while surveys suggest several times more

| Measure | Value | Date | Source |
|---|---|---|---|
| Registered visual disability | 185,523 (8.68% of 2.14m registered disabled) | 31 Dec 2021 | [NADT](https://nadt.or.th/en/stat65.html) |
| Registered visual disability | 184,711 (8.58% of 2.15m) | 31 Dec 2022 | [DEP](https://www.dep.go.th/images/uploads/files/situation-Dec65-1.pdf) |
| Registered visual disability (latest) | **177,999 (8.14% of 2,186,769)** | 30 Jun 2024 | [DEP](https://dep.go.th/images/uploads/files/03062567.pdf) |
| Bangkok registered disabled (all types) | 104,116 (~4.8% of national) | 30 Jun 2024 | same |
| Seeing difficulty among adults 18+ (Washington Group survey) | **0.90%** (female 1.01%, male 0.77%) | 2022 survey | [Washington Group](https://www.washingtongroup-disability.com/fileadmin/uploads/wg/Documents/Country_Disability_Reports/WG_Country_Disability_Report_-_Thailand__WG_07.08.2025_.pdf) |
| Blind, aged 50+ (Rapid Assessment of Avoidable Blindness, RAAB) | 0.6% ≈ **100,532** people; severe impairment ≈ 212,263; moderate ≈ 1,044,201 | 2012–13 (older) | [PLoS ONE / PMC4263597](https://pmc.ncbi.nlm.nih.gov/articles/PMC4263597/) |
| Cataract share | **69.7% of blindness**, 77.1% of severe impairment | 2012–13 | same |
| Government headline count (all disabilities) | "More than 3.88 million" (basis not stated) | Dec 2025 event | [thailand.go.th](https://www.thailand.go.th/issue-focus-detail/from-welfare-to-opportunity-thailand-reshapes-disability-inclusion-policies) |

The registry is **falling** while the population ages: 185,523 → 184,711 → 177,999. A seeing-difficulty rate of 0.90% among adults implies several times the registered number (my inference, using an unsourced estimate of Thailand's adult population). The ministry's 3.88 million total is **about 77% above the registry** and should not be mixed with it.

For a device designer, the RAAB numbers cut both ways. The users are mostly older people. And about 70% of blindness among those aged 50+ comes from **treatable cataract** — for them, surgery beats any sensor.

### Policy money is small, and quotas go unmet

| Item | Figure | Date | Source |
|---|---|---|---|
| Disability allowance | **800 baht/month**; proposed 1,000 baht for under-18s without a state welfare card (pending Cabinet) | Jun 2026 | [Pattaya Mail](https://www.pattayamail.com/thailandnews/thailand-approves-proposal-to-raise-disability-allowance-to-1000-baht-552262) |
| Public-sector employment quota (1:100) | **19.9% filled** (3,488 of 17,506); down from 10,594 employed in 2018 | 2022 | [Nation](https://www.nationthailand.com/sports/40029814) |
| Working-age registered disabled in employment | 21.77% of 848,517 | Jun 2024 | [DEP](https://dep.go.th/images/uploads/files/03062567.pdf) |
| Special schools / vocational centres for blind people | 14 / 5 | 2014 (older) | [DTAM Journal](https://www.dtam.moph.go.th/wp-content/uploads/e-book/DTAM-Journal/DTAM_Journal_12-2/files/basic-html/page88.html) |
| Guide dogs | TAB knew of **one** Thai user | 2018 | [Bangkok Post](https://www.bangkokpost.com/lifestyle/social-and-lifestyle/1614830/dogs-purpose) |
| IAPB eye-health investment case | US$117M (2026–30) → **US$2.28bn** benefit (~19.5×, derived); 97 traffic deaths averted | 2026 | [IAPB booklet](https://assets.nationbuilder.com/iapb/pages/10129/attachments/original/1775801147/Thailand_Investment_Case_Booklet.pdf) |

The work available to blind Thais is concentrated in massage, lottery-ticket selling and street music, and all three collapsed during COVID-19. Chiang Mai's blind association said its members were hit "at about double the rate" of others ([Chiang Mai Citylife](https://www.chiangmaicitylife.com/citynews/local/the-blind-are-doubly-vulnerable-say-blind-associations/)).

The employment figures (36.5% employed in 2021 per NADT vs 21.77% in 2024 per DEP) **are not comparable**. In 2021, 49.3% of records had no data, against 4.71% in 2024.

### Streets and stations: standards arrived late and get undercut

In May 2024, the Bangkok Metropolitan Administration (BMA) adopted **10 sidewalk standards**, with tactile paving as standard #9, an initial goal of 1,000 km of barrier-free sidewalk, and 10 cm curb ramps cut down from 18.5 cm ([Khaosod English](https://www.khaosodenglish.com/life/2024/05/01/bangkok-makes-progress-in-improving-sidewalks-and-sets-10-standards/)). Nine months later, **new bus shelters blocked tactile tiles at 5 locations**. Each shelter cost 230,000–320,000 baht, and officials blamed narrow sidewalks and buried utilities ([Pattaya Mail](https://www.pattayamail.com/thailandnews/bangkoks-new-bus-stops-block-blind-walkway-tiles-at-5-locations-authorities-adjust-pathways-490713)).

The Supreme Administrative Court ordered elevators at the **23 BTS stations** that lacked them, by 21 Jan 2016. The BMA missed the deadline. Compensation suits were dismissed in 2019 and again in Sept 2024, the latter a **148m baht** claim ([Nation Thailand](https://www.nationthailand.com/in-focus/30365194); [Thai PBS World](https://old.thaipbsworld.com/administrative-court-rejects-compensation-for-lack-of-disabled-access-to-bts)). The MRT is described as having elevators at every station ([WheelchairTravel.org](https://wheelchairtravel.org/bangkok-public-transportation/)). The only audible-crossing figure found is a 2019 plan to add them at 54 zebra crossings ([Nation Thailand](https://www.nationthailand.com/in-focus/30374155)). No current total exists in the sources.

### How blind Bangkokians actually travel

| Survey of 313 TAB members, Bangkok and vicinity (Feb–Mar 2021) | Value |
|---|---|
| Travel alone | **80.19%** |
| Main trip purpose: work | 55.27% |
| Never received O&M training | **34.82%** |
| Device obtained by buying it | **77.32%** (hospital 4.47%, association 1.92%) |
| White cane (share of 374 aid mentions / share of people) | 68.45% / **81.8%** (256 of 313) |
| Apps (Google Maps 18.53%, ViaBus 3.51%, Grab 2.88%) | 21.12% of mentions |
| Smart cane / smart glasses | **2.14% / 0.53%** of mentions |
| BTS/MRT among transport modes | 19.54% of mentions |
| Used current aid for more than 10 years | 53.99% |

Source: [Pukkaew 2023, CUSRI Journal of Social Research 46(1)](https://cusri.chula.ac.th/wp-content/uploads/2023/12/The-use-of-Travel-Assistive-Technology.pdf). Percentages are of mentions, not people, unless stated.

On the digital side, Be My Eyes' AI assistant (Be My AI) **supports Thai**. A Knorr Thailand partnership launched on 20 Mar 2025 ([Be My Eyes](https://www.bemyeyes.com/blog/be-my-eyes-and-knorr-thailand-partner-to-launch-ai-and-human-assistance)). I found no figures on Thai screen-reader or text-to-speech use, the Thai Telecommunication Relay Service (TTRS), or the NHSO assistive-device list (NHSO runs the universal health coverage scheme). The survey says free claim schemes exist, but delays leave users short of replacement canes.

## Testing the three ideas against the numbers

### Idea 1 — simulation plus splatting: proven pipeline, real buyer, one trap

| For | Figure | Source |
|---|---|---|
| A published SUMO→UE5 city model works | TraCI streaming, thousands of vehicles; users rated 3D vs 2D at **M = 4.71/5 (n = 20)**; sound raised realism to 4.00 | [arXiv 2604.08497 (2026)](https://arxiv.org/html/2604.08497v1) |
| Splat standards matured | glTF `KHR_gaussian_splatting`; Cesium streams splats in CesiumJS and Cesium for Unreal; SPZ compression saves **up to 90% vs PLY** | [Cesium, Apr 2026](https://cesium.com/blog/2026/04/27/3d-gaussian-splats-lod/) |
| Blender can handle splats | KIRI 3DGS Render v5.0: free, Apache-2.0, Blender 5.1, Eevee rendering; splat deformation is "experimental" | [CG Channel, Jun 2026](https://www.cgchannel.com/?p=176389) |
| Dynamic street splats | Street Gaussians separates vehicles from background; **135 FPS at 1066×1600**, trains in under 30 min | [arXiv 2401.01339](https://arxiv.org/abs/2401.01339v3) |
| Thai demand | National digital twin (2028–32), GISTDA Pattaya, VISSIM used on Bangkok sites | see the university and smart-city tables above |
| Benchmark | Virtual Singapore: >50 TB of data, ~5,500 km of roads mobile-mapped, 0.3 m accuracy; launched 2014, completed 2022 | [Wikipedia](https://en.wikipedia.org/wiki/Virtual_Singapore) |

| Against | Figure | Source |
|---|---|---|
| Splats carry no simulation data | The ETH model still needs SUMO network XML for lanes and signals | [arXiv 2604.08497](https://arxiv.org/html/2604.08497v1) |
| Vissim cost is opaque | Quote-only; 4 tiers; pedestrian module (Viswalk) included only in the top "Automotive" tier | [PTV](https://www.ptvgroup.com/en/products/ptv-vissim/pricing) |
| Market forecasts are speculative | Digital twin market US$21.14bn (2025) → US$149.81bn (2030), 47.9% CAGR; no Thai figure | [MarketsandMarkets](https://www.marketsandmarkets.com/ResearchInsight/digital-twin-market-size.asp) |
| Thai adoption barriers | Cost, skills, regulation, weak owner demand | [Chula ETD 2023](https://digital.car.chula.ac.th/chulaetd/12608) |

The trap is Blender. It suits **offline cinematic renders**: export SUMO trajectories and keyframe them. It is not a live co-simulation host. The working 2026 route is SUMO plus a TraCI bridge into **Cesium for Unreal**, with your own splat tiles in place of Google's ([Cesium](https://cesium.com/blog/2026/04/27/3d-gaussian-splats-lod/)).

Vissim belongs in the stack only when a Thai client already holds a licence. Because Thai academics publish in VISSIM, its outputs are the benchmark to validate against. SUMO's licence (believed to be Eclipse Public License 2.0) was **not verified**.

### Idea 2 — blind sensor set: compelling need, hostile economics

| Product | Price (USD) | Approach | Status / criticism | Source |
|---|---|---|---|---|
| WeWALK Smart Cane 2 / Cane+ 2 | 850 / 1,150 | Detects ground and overhead obstacles; phone-linked | Bulkier handle | [TechCrunch, Jan 2025](https://techcrunch.com/2025/01/10/these-startups-are-making-smarter-canes-for-people-with-visual-impairments) |
| Glidance Glide | 1,500 (1,799 with subscription) | Wheeled robot, stereo depth cameras | Shipping "about a year away" in Jan 2025 | same |
| Ray-Ban Meta Gen 2 + Be My Eyes | from ~379 (other Meta variants from 299) | Camera + AI | Not built for accessibility | [OneDayAdvisor, Aug 2026](https://www.onedayadvisor.com/2026/08/best-smart-glasses-for-visually.html?m=0) |
| Envision Glasses | 2,499 | Camera + AI (text, scenes, faces) | — | same |
| OrCam MyEye 3 Pro | 3,689–4,490 | Clip-on camera, offline | **Company pivoted to hearing aids** | same |
| Sunu Band | — | Ultrasonic sensing to ~4.3 m, haptics | **Discontinued** | [APH](https://aph.org/product/sunu-band) |
| PathSense (CMKL, Thai) | THB 25,000 in funding to date; seeking a THB 200,000 depa grant | Camera image every 2 s → cloud AI → audio | No user-test numbers; struggles in rain | [CMKL](https://aii.cmkl.ac.th/articles/2025-pathsense) |

The need is real, and it sits at body height. Bangkok's hazards — poles, shelter frames, vendor awnings, signs — are things a cane, which sweeps the ground, misses. The evidence: 84,095 footpath complaints, more than 830 Bangkok sidewalk injuries a year, and tactile paving that leads into obstacles. Eighty percent of blind survey respondents travel alone, mostly to work.

The economics are hostile. A US$850 WeWALK costs about **35–38 months of the 800-baht allowance** (my calculation at an assumed 30–33 THB/USD), and 77% of users already pay for their canes themselves. Electronic aids were about 3% of travel-aid mentions in 2021. The general benchmark for abandoning assistive technology is **29.3%**, and **17–50%** for optical aids. Both figures come from Phillips & Zhao in 1993, so they are old and not specific to electronic travel aids (ETAs) ([PMC12832816 review](https://pmc.ncbi.nlm.nih.gov/articles/PMC12832816/)). A 2025 study found 87% of blind and low-vision people *interested* in AI visual assistants, which measures interest, not use (same review).

The academic record repeats the warning. A 2023 survey of 54 SLAM-for-blind studies found that devices tend to be heavy and uncomfortable, and that most were tested in static or simple environments ([arXiv 2212.04745](https://arxiv.org/html/2212.04745v6)). Thailand has produced many ultrasonic-cane prototypes, and none shows evidence of reaching market.

The defensible design follows from these numbers:
- **Detect head- and body-height obstacles** and signal them with haptics.
- **Work alongside the cane, not replace it.**
- **Keep it light.**
- **Price it under roughly 3,000–5,000 baht**, or route it through NGO or fund financing. This price ceiling is an inference from the allowance, not a sourced figure.

Don't compete on "describe the scene". Camera glasses at US$299–379 running Be My AI in Thai already do that.

### Idea 3 — drones: excellent capture tool, weak real-time story, heavy permits

| Capture metric | Value | Source |
|---|---|---|
| DJI Matrice 4E | **£3,940** inc. UK VAT; 4/3-inch 20 MP mechanical-shutter camera; optional RTK | [Heliguy](https://www.heliguy.com/products/dji-matrice-4e/) |
| DJI test, 0.16 km² site at 1.5 cm GSD | Nadir 7m58s / 856 photos; Smart Oblique **33m24s / 3,011 photos**; GSD 1.563–1.632 cm; 3D RMSE 3.5 cm (RTK) → 3.2 cm (with ground control points) | [DJI Enterprise](https://enterprise-insights.dji.com/blog/dji-matrice-4-enterprise-efficiency-and-accuracy-comparison-zenmuse-p1) |
| Implied throughput (derived) | ~0.25–0.3 km² per flight-hour at 1.5 cm GSD → **~3–4 flight-hours per km²**; ~1 hour per km² at 3 cm | my arithmetic from DJI figures |
| City-scale splat example | Redmond campus: 3.7 km², 20,169 photos, **110M splats** (≈30M per km², derived), 3 cm GSD | [Cesium](https://cesium.com/blog/2026/04/27/3d-gaussian-splats-lod/) |
| GPU ceiling | 24 GB RTX 3090 runs out of memory above ~11M Gaussians; 40 GB A100 can't train more than 20M | [CityGaussian, arXiv 2404.01133](https://arxiv.org/html/2404.01133v3) |
| Real-time splatting on the drone | ExploreGS: 50 s on Jetson Orin NX, PSNR 24.35 — **one room** | [arXiv 2505.10578](https://arxiv.org/html/2505.10578v1) |
| Storage (estimate) | ~24 GB uncompressed PLY for 110M splats; ~2–3 GB after SPZ | my estimate, ~236 bytes per splat |

| Thai rule | Requirement | Source |
|---|---|---|
| Registration | Both the telecoms regulator (NBTC, for ownership and radio) **and** CAAT (operator, drone, pilot certificate valid 2 years); Thai SIM needed | [TAT News, Dec 2025](https://www.tatnews.org/2025/12/flying-a-drone-in-thailand-updated-guide-for-tourists/) |
| Per-flight approval | Through CAAT's drone portal **≥3 days ahead**, plus email to the police Anti-Drone Centre | same; [The Nation](https://www.nationthailand.com/news/general/40054730) |
| Insurance | ≥ THB 1,000,000 third-party liability | [TAT News](https://www.tatnews.org/2025/12/flying-a-drone-in-thailand-updated-guide-for-tourists/) |
| Limits | 90 m height ceiling; 9 km from airports; daylight only (06:00–18:00 without approval); visual line of sight | same; [The Nation](https://www.nationthailand.com/news/general/40054730) |
| Urban areas / government sites | **Prohibited unless authorised** | [TAT News](https://www.tatnews.org/2025/12/flying-a-drone-in-thailand-updated-guide-for-tourists/) |
| Border zones | Notice No. 16 (from 26 Jun 2026): 7 border provinces | same |
| Penalties | Up to 1 year in prison and/or THB 40,000 fine | same |

"Real-time" splatting at city scale is not supported by the evidence. On-drone reconstruction has been shown only for a single room. One km² at 1.5 cm GSD takes several flight-hours, and at Redmond's density it would hold about 30M splats. That is nearly three times what a 24 GB GPU can train in one block.

What *is* supported is **near-real-time at site scale**. Fly a construction site, bridge or intersection, train it in the cloud the same day, and stream it through Cesium.

In Bangkok, the 9 km buffers around Suvarnabhumi and Don Mueang cover much of the metro area (my inference, not mapped). Add per-flight approval and the ban on urban overflight, and the case for **partnering with a licensed Thai operator, or with GISTDA or BMA**, is overwhelming. Faces and number plates at 1.5–3 cm GSD probably count as personal data under Thailand's Personal Data Protection Act (PDPA) — my inference, not sourced — so blur source images before training.

### What to build first, in order

| Step | Build | Why the numbers point here | Main risk |
|---|---|---|---|
| 1 | **Single-site city model**: one Bangkok intersection plus ~500 m of footpath. SUMO network from OpenStreetMap (OSM) → TraCI → Cesium for Unreal, with an SPZ splat captured by phone or a licensed drone operator | Proven pipeline (2026); a Thai VISSIM benchmark to validate against (KMUTNB 2024: −31% delay, 3.5× conflict gap); government twin demand; roads + footpaths = ~48% of Traffy complaints | Splat-to-network alignment; PDPA blurring |
| 2 | **Footpath obstacle layer inside the same model**: tag body- and head-height obstacles along the route with TAB walkers | 84,095 footpath complaints; tactile paving blocked at 5 sites; ~830 Bangkok sidewalk injuries/yr | Automated obstacle extraction from splats is **unproven**; tag by hand at first |
| 3 | **Low-cost haptic head-height module**, co-designed and trialled with TAB on the step-2 route | 80% travel alone; 34.8% untrained; canes miss head height | Price (800-baht allowance), ~29% abandonment benchmark, past Thai prototypes never shipped |
| 4 | **Drone capture service** for depa/GISTDA site twins, never pitched as city-wide real-time | £3,940 drone, 3–5 cm accuracy; 105 smart-city areas targeted by 2027 | Per-flight CAAT approval, urban overflight ban, border notices that keep changing |

## Twelve figures to handle with care

| Figure | Problem | How to use it |
|---|---|---|
| Bangkok TomTom rank 161 → 3 | Ranking method changed between editions | Quote 67.9% and +1.3 pp, not the rank jump |
| Hat Yai rank 7 vs 16 | Seasia text and table disagree | Check the TomTom primary page |
| Road deaths 18,218 (WHO, 2021) vs 17,447 (DDC, 2024) | Different methods and years | Don't present as a trend |
| Traffy 588,842 / 79% (2024) vs 865,000 / ~81% (2025) vs 1.37m / 77% national | Different scopes; self-reported; "addressed" ≠ fixed | Name scope and date every time |
| Rail network ~280 km | Green Line length garbled in the DRT PDF | Label as approximate |
| BMA FY2027 revenue lines | 23 + 70 + 29 ≠ 93bn | Use the total only |
| Clean Air Bill votes 308 / 309 / 611–3 | Sources conflict; 611–3 unconfirmed | Cite the 21 Oct 2025 House passage only |
| Disabled people: 3.88m vs 2.19m registered | Basis of 3.88m not stated | Use the DEP registry |
| Disabled employment 36.5% (2021) vs 21.77% (2024) | Very different shares of "no data" | Don't compare |
| HSR Phase 1: 55.98% / 2030 vs "~50%" / ~2031 | Sources disagree | Cite the Aug 2026 ministry figure, with the conflict noted |
| Assistive-tech abandonment ~29% | 1993 figure covering all AT, not ETAs | Use as a general benchmark only |
| Green space 7.6 m²/person; Bangkok fleet "11–12m" | Year missing / unverified | Flag, or replace with a DLT or BMA primary source |

## Conclusion

The data changes the question from "which technology is most impressive" to "where does Thai urban service actually break". It breaks in delivery and maintenance, not modelling:
- **Delivery:** an HSR 34.5 points behind plan, a 2016 BTS elevator deadline still in court in 2024.
- **Maintenance:** about 800 street-level complaints a day, and bus shelters installed on top of the city's own new tactile standard.

Thai engineers already have VISSIM models. What they lack is a way to make those models persuasive to the district offices, contractors and residents who decide whether a footpath gets fixed. That is where a creative technologist adds value, and none of the sources describe anyone in Thailand supplying it yet. It also links the three ideas: the intersection model is the product, the footpath obstacle layer is its most socially valuable feature, and the drone is just how you capture it.

The biggest open risk is not technical. It is whether blind Thais themselves, reached through TAB and Thai-language communities this research couldn't search, confirm that head-height obstacles are their main problem. Interview them before writing any firmware. Then use the same model to show a district office what its own bus shelter did to its own tactile path.
