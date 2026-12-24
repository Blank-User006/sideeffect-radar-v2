# SideEffect Radar v2

An anonymous Hinglish medicine side-effect intake app and reviewer dashboard. Users describe what happened in their own words (Hindi in Roman letters mixed with English). A rule-based extractor maps medicines and side effects to standard terms, stores anonymous reports in SQLite, detects short-term spikes, and displays patterns for human drug-safety reviewers.

> **Important disclaimer:** SideEffect Radar v2 flags statistical patterns for human expert review. It **never** declares a medicine unsafe, diagnoses a condition, or gives medical advice. **Not medical advice.**
>
> **Synthetic data notice:** `synthetic_responses_raw.tsv` contains **500 synthetic demo rows**. When loaded, every TSV row and the 5-row 24-hour demo spike are tagged `channel = "synthetic"` (`is_synthetic = 1`), and the dashboard displays a **"Showing synthetic demo data"** banner.

---

## Running on Windows

Use **Python 3.12** (`py -3.12`). The MuRIL model needs `onnxruntime`, which has no build for Python 3.15 yet. **Do not create a virtual environment.**

### Prerequisites
- Python 3.12 and Node.js + npm
- Install backend packages (once), from the project root:

```powershell
py -3.12 -m pip install --user -r backend/requirements.txt -r backend/requirements-dev.txt
```

- Download the MuRIL model files (once, about 125 MB, into `backend/model/`, which git ignores):

```powershell
py -3.12 backend/download_model.py
```

### 1. Load synthetic demo data (SQLite)
From the project root (`sideeffect-radar-v2`):

```powershell
py -3.12 -m backend.load_synthetic --reset
```

The backend also loads the demo data by itself on first start if the database is empty.

What the loader does:
- Reads all 500 rows from `synthetic_responses_raw.tsv`.
- Shifts timestamps forward so the 50-day span ends yesterday (strictly before the 24-hour spike window).
- Adds a small 5-row synthetic demo spike in the last 24 hours (`Telmisartan -> Itching`) so the spike alert card is active out of the box.
- Strips known generator artifact `"koi symptom tha hi nahi"` (29 rows) and handles `"Don't know"` pasted into free text (30 rows).
- Marks every loaded and demo-spike row as `synthetic`.

### 2. Start the backend API (port 8000)
Open Terminal 1 in the project root. Set a reviewer passcode for testing, then start the server:

```powershell
$env:REVIEWER_KEY="test123"
py -3.12 -m uvicorn backend.main:app --reload --port 8000
```

Without `REVIEWER_KEY` on your laptop, the dashboard is open to anyone on `localhost` (handy for quick checks).

- Health check: `http://127.0.0.1:8000/api/health` (shows `"muril": "loaded"` when the model is working)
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

## MuRIL model (hybrid extraction)

Every report is read by two methods:
1. **Dictionary** (`backend/extractor.py`): Hinglish phrases, spelling fixes and negation rules. Also finds the medicine.
2. **MuRIL** (`backend/muril_extractor.py`): our fine-tuned `google/muril-base-cased` model, compressed for small servers (Latin-script vocabulary only, ONNX format, int8). About 117 MB, needs no PyTorch.

The results are combined:
- Effects from both methods are merged without duplicates.
- A MuRIL effect is dropped if the dictionary found it negated (`chakkar nahi aaya` never becomes Dizziness).
- MuRIL's "No reaction" only counts when no effect was found.

Each effect in the API response has `found_by`:
- `dictionary`: found only by the dictionary
- `muril`: found only by MuRIL (also has `confidence`, 0 to 1)
- `both`: found by both (also has `confidence`)

Each report also has `extractor`: `dictionary+muril` or `dictionary`.

Turning MuRIL on and off:
- `USE_MURIL=1` (default): hybrid mode.
- `USE_MURIL=0`: dictionary only.
- If the model files or `onnxruntime` are missing, or the startup self-test fails, the app logs one warning and runs dictionary-only. It never crashes because of MuRIL.

Model source: `anu1234radha/sideeffect-muril-onnx` on Hugging Face (`model_int8.onnx`, `id_map.npy`, `tokenizer.json`, `radar_config.json`).

Measured on Linux: about 320 MB memory for the whole running server (MuRIL model plus the medicine list), about 60 ms per prediction.

---

## Who can see what

| Who | Can open |
|---|---|
| Public (website, QR code, Google Form) | Report page and About only |
| Reviewers with the passcode | Dashboard, Alerts, Needs review |

- The lock is on the backend: every endpoint that reads reports, stats or alerts needs the header `X-Reviewer-Key` with the `REVIEWER_KEY` value. Submitting a report (`POST /api/reports`, `POST /report`) stays open.
- The website opens on the Report page. Reviewers click **Reviewer** at the bottom of the sidebar and enter the passcode. It is kept only for that browser tab session (`sessionStorage`); **Log out** clears it.
- After 10 wrong passcodes in a minute from one network, further tries are refused for a minute.
- If the server runs on Postgres (deployed) and `REVIEWER_KEY` is not set, the dashboard endpoints stay locked (503) rather than open. `/api/health` shows `reviewer_lock`: `on`, `open` (laptop without a key) or `misconfigured`.

---

## Report photos (optional)

People can add up to **2 photos** to a report, for visible effects such as a rash or itching.

- Optional, with its **own consent tick** separate from the report consent.
- Every photo is shrunk (longest side 1600 px) and re-encoded as a new JPEG, in the browser and again on the server. This removes EXIF data such as **GPS location** and camera details.
- Accepted: JPG, PNG, WEBP (phones' HEIC photos are converted in the browser). Up to 8 MB each after preparation.
- **Never public.** Reviewers open them from the dashboard (the "1 photo" / "2 photos" tag) after the passcode. The backend fetches each photo from storage, so no storage link is ever shown.
- **Deleted automatically** after `PHOTO_RETENTION_DAYS` (default 90): the server checks shortly after starting and every 6 hours. Admin reseed also deletes all photos.
- The app does not analyse photos; they are for the human reviewer.

Where photos are stored:

| Where v2 runs | Photo files | Database |
|---|---|---|
| Laptop (SQLite, no Supabase settings) | `backend/uploads/` (ignored by git) | `report_photos` table: report id, storage name, size, delete date |
| Deployed with `SUPABASE_URL` + `SUPABASE_SERVICE_KEY` | Private Supabase Storage bucket `report-photos` | same table in Supabase Postgres |
| Deployed without those settings | Photo upload is turned off (reports still work) | |

Supabase setup for photos: **Storage -> New bucket**, name `report-photos`, **Public bucket: off**. Then add `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` on Render. `/api/health` shows `photos`: `supabase`, `local` or `off`.

API: `POST /api/reports` accepts `photos` (list of base64 images, up to 2) and `photo_consent: true`. Reviewers: `GET /api/reports/{id}/photos` and `GET /api/photos/{photo_id}`.

---

## Medicine list

Medicines are found in this order:
1. The curated dictionary in `backend/extractor.py` (common brands, with spelling fixes). These give the grouped names used on the dashboard, for example "Calcium supplement".
2. The large Indian medicine list (`backend/medicine_list.py`): about 254,000 brands from the [Indian Medicine Dataset](https://github.com/junioralive/Indian-Medicine-Dataset) (MIT license). For example "Zerodol SP" becomes "Aceclofenac + Paracetamol".
3. If neither knows it, the typed name is kept and the report goes to the "Medicine not in list" review queue.

The app uses the small file `backend/data/medicine_index.json.gz` (1.5 MB, committed). To rebuild it after downloading a newer `indian_medicine_data.csv` into `backend/data/` (the CSV is ignored by git):

```powershell
py -3.12 backend/build_medicine_list.py
```

Inside free text, only unambiguous brand names are matched, and ordinary English words (from `backend/data/text_stopwords.txt`) are never treated as medicines. `/api/health` shows `medicine_list` status.

---

## Review queue ("Needs review" on the dashboard)

Reports the system could not fully read are listed for reviewers, so nothing a user writes is silently lost:
- **Side effect not read**: no side effect was found and it is not a "no reaction" report.
- **Medicine not in list**: the medicine typed in the form is not in the medicine list (saved with `medicine_source = "not_in_list"`).

API: `GET /api/review-queue?kind=effect` or `?kind=medicine` (optional `limit`, default 20). Duplicates are left out.

Reviewers read these regularly and add the new words to `backend/extractor.py`, or new medicines to the medicine list. New examples can also go into MuRIL's next training round.

---

## Deployment (Supabase + Render + Vercel)

### Supabase (database)
1. Create a project (region EU West).
2. **Connect** -> **Session pooler** -> copy the connection string and put in your database password. This is `DATABASE_URL`.
3. The backend creates its tables on first start and loads the demo data if the database is empty.

### Render (backend)
New -> Web Service -> connect the GitHub repo, then:

| Setting | Value |
|---|---|
| Region | Frankfurt |
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt && python download_model.py` |
| Start Command | `python -m uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Instance type | Free |

Environment variables:

| Name | Value |
|---|---|
| `PYTHON_VERSION` | `3.12.8` |
| `DATABASE_URL` | Supabase Session pooler string |
| `ALLOWED_ORIGINS` | your Vercel URL(s), comma-separated, no trailing slash |
| `ADMIN_KEY` | a long random string (protects `POST /api/admin/reseed`) |
| `FORM_KEY` | a long random string (Google Form script sends it as `X-Form-Key`) |
| `REVIEWER_KEY` | the reviewer passcode for the dashboard (long, not shared publicly) |
| `SUPABASE_URL` | Supabase **Project URL** (Project Settings -> Data API), e.g. `https://abcd.supabase.co` |
| `SUPABASE_SERVICE_KEY` | Supabase **secret key** (`sb_secret_...`) or the legacy `service_role` key. Server only, never in the frontend |
| `PHOTO_BUCKET` | optional, default `report-photos` |
| `PHOTO_RETENTION_DAYS` | optional, default `90` |
| `USE_MURIL` | `1` |
| `RATE_LIMIT` | optional, reports per minute per network/device (default 15) |

The model is downloaded during the build, so it is not downloaded again each time the service wakes up. Check `https://<render-url>/api/health` after deploying.

The free plan sleeps after 15 minutes without use. The first request after that takes up to a minute; the frontend shows "Starting the server, this can take up to a minute." Open the site a few minutes before a demo.

### Vercel (frontend)
New Project -> import the repo, then:

| Setting | Value |
|---|---|
| Root Directory | `frontend` |
| Framework | Vite |
| Env var `VITE_API_URL` | your Render URL (Production and Preview) |

`frontend/vercel.json` makes page refreshes on `/report`, `/alerts` and `/about` work.

### Google Form
The Apps Script can keep sending `POST /report` with `{"medicine", "text", "consent", "source": "google_form"}` and the `X-Form-Key` header. Only the URL needs changing to the Render URL.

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
