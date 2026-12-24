# SideEffect Radar v2

An anonymous Hinglish medicine side-effect intake app and reviewer dashboard. Users describe what happened in their own words (Hindi in Roman letters mixed with English). A rule-based extractor maps medicines and side effects to standard terms, stores anonymous reports in SQLite, detects short-term spikes, and displays patterns for human drug-safety reviewers.

> **Important disclaimer:** SideEffect Radar v2 flags statistical patterns for human expert review. It **never** declares a medicine unsafe, diagnoses a condition, or gives medical advice. **Not medical advice.**
>
> **Synthetic data notice:** `synthetic_responses_raw.tsv` contains **500 synthetic demo rows**. When loaded, every TSV row and the 5-row 24-hour demo spike are tagged `channel = "synthetic"` (`is_synthetic = 1`), and the dashboard displays a **"Showing synthetic demo data"** banner.

---

## Running on Windows

Use `py` (not `python`). **Do not create a virtual environment.**

### Prerequisites
- Python with `fastapi`, `uvicorn`, and `pydantic` installed (SQLite uses Python's built-in `sqlite3`)
  - If missing: `py -m pip install fastapi uvicorn pydantic`
- Node.js + npm

### 1. Load synthetic demo data (SQLite)
From the project root (`sideeffect-radar-v2`):

```powershell
py -m backend.load_synthetic --reset
```

What the loader does:
- Reads all 500 rows from `synthetic_responses_raw.tsv`.
- Shifts timestamps forward so the 50-day span ends yesterday (strictly before the 24-hour spike window).
- Adds a small 5-row synthetic demo spike in the last 24 hours (`Telmisartan -> Itching`) so the spike alert card is active out of the box.
- Strips known generator artifact `"koi symptom tha hi nahi"` (29 rows) and handles `"Don't know"` pasted into free text (30 rows).
- Marks every loaded and demo-spike row as `synthetic`.

### 2. Start the backend API (port 8000)
Open Terminal 1 in the project root:

```powershell
py -m uvicorn backend.main:app --reload --port 8000
```

- Health check: `http://127.0.0.1:8000/api/health`
- Interactive API docs: `http://127.0.0.1:8000/docs`

### 3. Start the frontend (port 5173)
Open Terminal 2:

```powershell
cd frontend
npm install
npm run dev
```

- Dashboard: `http://localhost:5173`
- Report form: `http://localhost:5173/report`
- QR source link: `http://localhost:5173/report?source=qr` (saves reports with `channel = "qr"`)
- Alerts & 30-day counts: `http://localhost:5173/alerts`
- About & methodology: `http://localhost:5173/about`

---

## Backend API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Service health check |
| `POST` | `/api/reports` | Submit an anonymous report (`consent: true`, `text` min 8 chars, optional `medicine` and `channel`) |
| `GET` | `/api/reports` | List recent reports (filters: `date`, `medicine`, `channel`, `include_duplicates`, `limit`, `offset`) |
| `GET` | `/api/medicines` | List medicines with non-duplicate report counts |
| `GET` | `/api/effects` | Side-effect counts per medicine over the last 30 days (optional `medicine` filter) |
| `GET` | `/api/medicines/{medicine}/effects` | Side-effect counts for one medicine over the last 30 days |
| `GET` | `/api/alerts` | Spike alerts: `>= 3` non-duplicate reports in 24h AND `> 2x` daily average of the previous 14 days |
| `GET` | `/api/stats/channels` | Non-duplicate counts by channel (`web`, `qr`, `google_form`, `synthetic`) |
| `GET` | `/api/stats/daily` | Non-duplicate counts per day (optional `month=YYYY-MM`, `medicine`) |
| `GET` | `/api/stats/monthly` | Non-duplicate counts per month (optional `medicine`) |
| `GET` | `/api/stats/summary` | Totals, duplicate count, `% of reports where a side effect was recognised`, `has_synthetic`, top spike alert |
| `GET` | `/api/dictionary` | Live summary of medicine and side-effect dictionary entries |

---

## Data Protection & Privacy Rules

- **18+ consent required:** Reports with `consent: false` are rejected (`HTTP 422`).
- **No PII stored:** No names, emails, phone numbers, locations, IP addresses, or device IDs are saved in SQLite, files, or logs.
- **Duplicate detection:** Reports with the same normalized text and resolved medicine within 10 minutes are saved with `is_duplicate = true`, labeled `"Duplicate"` in the feed, and excluded from counts, charts, recognition %, and spike alerts.
- **Dual in-memory rate limiting:** `POST /api/reports` enforces a 15-requests-per-60-seconds sliding window per **salted HMAC hash of the client IP** AND per **salted HMAC hash of `X-Device-Id`** (when provided). Rotating or omitting `X-Device-Id` cannot bypass the limit. The random HMAC salt lives only in memory per process startup; raw IP addresses and device IDs are never stored, logged, or returned.
- **No secrets in code:** No API keys, passwords, or credentials are committed.

---

## Extractor Dictionary (`backend/extractor.py`)

Built from general Hinglish knowledge, common Indian medicine brands/classes, and the synthetic dataset templates. Repeated-letter spelling variants (e.g., `khujlii` -> `khujli`, `chakkaar` -> `chakkar`) are matched via a secondary repeat-collapsed pass. Negation is scoped per clause (splitting on punctuation and markers like `bas`, `lekin`, `magar`, `but`, while keeping body-part postpositions like `"skin par"` intact).

### Medicine Brand / Generic / Class Mappings

- **Amlodipine**: `amlodipine`, `amlokind`, `stamlo`
- **Amoxicillin**: `amoxicillin`, `amoxycillin`
- **Amoxicillin + Clavulanic acid**: `amoxyclav`, `augmentin`
- **Antacid**: `acidity ki dawai`, `antacid`, `digene`, `gas ki dawai`, `gelusil`
- **Antibiotic (unspecified)**: `antibiotic`
- **Aspirin**: `aspirin`, `ecosprin`
- **Atorvastatin**: `atorva`, `atorvastatin`
- **Azithromycin**: `azee`, `azithral`, `azithromycin`
- **Blood pressure medicine (unspecified)**: `blood pressure ki dawai`, `blood pressure medicine`, `blood pressure tablet`, `bp dawai`, `bp ki dawa`, `bp ki dawai`, `bp ki goli`, `bp tablet`, `hypertension medicine`
- **Calcium supplement**: `calcium`, `calcium supplement`, `calcium tablet`, `shelcal`
- **Cetirizine**: `alerid`, `cetirizine`, `cetrizine`, `cetzine`, `okacet`
- **Ciprofloxacin**: `ciplox`, `ciprofloxacin`
- **Cold and flu tablet**: `cheston cold`, `cold & flu tablet`, `cold and flu`, `cold and flu tablet`, `jukam ki dawai`, `sardi ki dawai`, `sinarest`, `wikoryl`
- **Cough syrup**: `benadryl`, `cough syrup`, `khansi ka syrup`, `khansi ki dawai`
- **Diabetes medicine (unspecified)**: `diabetes ki dawai`, `diabetes medicine`, `sugar ki dawa`, `sugar ki dawai`, `sugar ki goli`
- **Diclofenac**: `diclofenac`, `voveran`
- **Fexofenadine**: `allegra`, `fexofenadine`
- **Glimepiride**: `glimepiride`
- **Glimepiride + Metformin**: `glycomet gp`
- **Ibuprofen**: `brufen`, `ibuprofen`
- **Ibuprofen + Paracetamol**: `combiflam`
- **Iron supplement**: `ferrous sulfate`, `iron ki goli`, `iron supplement`, `iron tablet`, `livogen`
- **Levocetirizine**: `levocet`, `levocetirizine`
- **Losartan**: `losartan`
- **Metformin**: `glucophage`, `glycomet`, `glycomet 500`, `metformin`
- **Montelukast**: `montair`, `montelukast`
- **Multivitamin**: `b complex`, `becosules`, `multivitamin`
- **ORS (Oral Rehydration Salts)**: `electral`, `ors`
- **Omeprazole**: `omeprazole`, `omez`
- **Pantoprazole**: `pan 40`, `pan-40`, `pantocid`, `pantop`, `pantoprazole`
- **Pantoprazole + Domperidone**: `pan d`
- **Paracetamol**: `acetaminophen`, `calpol`, `crocin`, `dolo`, `dolo 650`, `dolo-650`, `pacimol`, `paracetamol`, `pcm`
- **Rabeprazole**: `rabeprazole`, `razo`
- **Telmisartan**: `telma`, `telma 20`, `telma 40`, `telma 80`, `telmisartan`
- **Telmisartan + Hydrochlorothiazide**: `telma h`
- **Vitamin D**: `calcirol`, `cholecalciferol`, `vit d`, `vitamin d`, `vitamin d tablet`, `vitamin d3`

### Standard Side-Effect Terms & Hinglish Variants

Optional mild qualifier words (`thoda`, `thodi`, `thode`, `halka`, `halki`, `bahut`, `bohot`, `bht`, `zyada`, `jyada`, `mild`, `slight`, `severe`, `tez`, `kafi`, `kaafi`) are permitted inside compound phrases like `"pet mein halka discomfort"` or `"sir mein tez dard"`.

- **Dizziness**: `chakkar`, `chakar`, `chakr`, `chkkr`, `chakkaar`, `chakkr`, `sir/sar ghoomna/ghumna`, `dizzy`, `dizziness`, `vertigo`, `lightheaded`, `light-headed`
- **Headache**: `sar/sir [mein/me/m] [qualifier] dard/pain/bharipan`, `sardard`, `sirdard`, `headache`, `head pain`, `migraine`
- **Abdominal discomfort**: `pet/stomach/tummy [mein/me/m] [qualifier] kharab/khraab/gadbad/gadbadi/dard/pain/upset/discomfort/ache/cramp/marod`, `petdard`, `upset stomach`, `abdominal pain/discomfort`, `gastric discomfort`
- **Bloating**: `pet/stomach [mein/me/m] [qualifier] bloated/bloating/phoolna/phulna/bhari`, `bloated`, `bloating`, `flatulence`, `gas ban raha/rahi`
- **Nausea**: `ji/jee/dil/man/mann [sa/thoda/halka] michla*/machla*`, `matli`, `ubkai`, `nausea`, `nauseous`, `queasy`, `ulti jaisa/jaisi/jaise`
- **Vomiting**: `ulti` (when not followed by `jaisa/jaisi`), `ultiyan`, `vomit`, `vomiting`, `threw up`, `throw up`, `puke`
- **Diarrhea**: `loose motion`, `loose motions`, `diarrhea`, `diarrhoea`, `patle dast`, `dast`, `pet chal*`
- **Constipation**: `kabz`, `qabz`, `constipation`, `constipated`
- **Acidity / Heartburn**: `acidity` (excluding `"acidity ki dawai"`), `heartburn`, `acid reflux`, `gerd`, `khatti dakar`, `dakar`, `jalan` (including `seene/chhati/pet/gale mein jalan`)
- **Itching**: `khujli`, `khujali`, `khujla*`, `khjli`, `kharish`, `itch`, `itching`, `itchy`, `itchiness`, `pruritus`
- **Skin rash**: `rash`, `rashes`, `hives`, `urticaria`, `laal/lal daane/dane`, `chakaate/chakatte`, `skin redness`, `skin/twacha/body par/pe laal daane/nishan`
- **Fatigue / Weakness**: `weakness`, `kamzori`, `kamjori`, `thakan`, `thakaan`, `thakavat`, `fatigue`, `tired`, `tiredness`, `low energy`
- **Drowsiness**: `drowsy`, `drowsiness`, `sleepy`, `sleepiness`, `susti`, `lethargy`, `lethargic`, `sedation`, `jhapki`, `jhamki`, `neend/nind` (when not negated as insomnia)
- **Insomnia**: `insomnia`, `sleeplessness`, `neend/nind nahi/nahin/nai/nhi/na aa/aayi/aai/aati/lagi`
- **Dry mouth**: `mouth dry`, `dry mouth`, `muh/munh/mooh/gala [bahut/thoda] sukh*/sookh*/dry*`
- **Altered taste**: `taste/swad/swaad [thoda/bahut/kuch] different/kharab/ajeeb/kadwa/kadva/bitter/metallic/bad/change*`, `dysgeusia`
- **Restlessness**: `bechaini`, `bechain`, `ghabrahat`, `ghabrahut`, `restless`, `restlessness`, `uneasy`, `uneasiness`, `anxiety`, `anxious`
- **Fever**: `bukhar`, `bukhaar`, `fever`, `high temperature`
- **Body ache**: `badan dard`, `body ache/pain`, `joint pain`, `jodo mein dard`, `muscle pain`
- **Cough**: `sukhi khansi`, `khansi/khaansi` (excluding `ki dawai`/`syrup`), `dry cough`, `cough` (excluding `syrup`/`drops`/`tablet`/`medicine`/`lozenge`)
- **Shortness of breath**: `saans/sans lene mein dikkat/phool*/ful*/takleef`, `shortness of breath`, `breathless/breathlessness`
- **Swelling**: `sujan`, `soojan`, `swelling`, `swollen`
- **Palpitations**: `palpitation`, `palpitations`, `dil ki dhadkan tez`, `dhadkan tez`, `racing heart`
- **Sweating**: `pasina`, `paseena`, `sweat`, `sweating`
- **Loss of appetite**: `bhook/bhookh kam/nahi/nahin/nai/nhi/lagna band`, `loss of appetite`, `low appetite`

### "No Reaction" & Generator Artifact Patterns
- **No reaction**: `koi [bhi] side effect/reaction/noticeable change/symptom/dikkat/problem/pareshani/asar/issue/takleef [feel] nahi/nahin/nai/nhi/na`, `no [noticeable/unusual/major/adverse/significant/serious] side effect(s)/reaction(s)/symptom(s)/issue(s)/problem(s)/change(s)`, `kuch [bhi] nahi hua`, `nothing happened/noticed/unusual`, `koi change nahi`.
- **Synthetic artifact stripped**: `koi symptom tha hi nahi` (removed before matching so contradicting synthetic rows preserve their real reported symptom).
