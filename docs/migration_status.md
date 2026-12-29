# Dawa Village — Migration Status Report (DRF + PostgreSQL + React + Docker)

**তারিখ:** 29 December 2026  
**Branch:** `feat/drf-postgres-migration` (`main` branch সম্পূর্ণ অক্ষত রাখা হয়েছে)  
**প্রজেক্ট লোকেশন:** `/Users/roni/Desktop/timothy_dawa_village`

---

## ১. কি কি করা হয়েছে (Completed)

### ক. Git, Skills ও এনভায়রনমেন্ট
- `main` ব্রাঞ্চ থেকে আলাদা ব্রাঞ্চ `feat/drf-postgres-migration` তৈরি করা হয়েছে।
- প্রজেক্টের বেস্ট প্র্যাকটিসের জন্য ১০টি স্কিল গ্লোবালি ইনস্টল ও ব্যবহার করা হয়েছে:
  - `django-patterns`, `django-security`, `django-tdd`, `django-celery`, `django-expert`
  - `postgresql-table-design`
  - `docker-compose-patterns`, `docker-build-strategies`
  - `frontend-design`, `vercel-react-best-practices`
- লোকাল PostgreSQL (`dawa_village`) ডাটাবেস তৈরি, মাইগ্রেশন এবং প্রাথমিক ডাটা সিড (`seed_dawa`) সম্পন্ন হয়েছে।

### খ. Backend — Django REST Framework + PostgreSQL (`backend/`)
- **`apps/accounts` (Auth & Single-Owner RBAC):**
  - ইমেইল-ভিত্তিক কাস্টম `AdminUser` মডেল (`owner` / `admin` রোল)।
  - PostgreSQL partial unique constraint (`unique_single_owner`) দিয়ে নিশ্চিত করা হয়েছে যাতে **একটির বেশি Owner** কখনো তৈরি না হয়।
  - SimpleJWT (token rotation + logout blacklist)।
  - `GET/PATCH /api/v1/auth/me/` — নিজের নাম, ইমেইল এবং পাসওয়ার্ড (`current_password` যাচাইসহ) পরিবর্তনের সুবিধা।
  - `AdminUserViewSet` — শুধুমাত্র `GET`, `POST`, `DELETE` সাপোর্টেড (`PUT`/`PATCH` বন্ধ; অন্য অ্যাডমিনের তথ্য এডিট করা যায় না)।
  - অ্যাডমিন ডিলিট শুধুমাত্র **Owner** করতে পারবে, এবং Owner নিজেকে ডিলিট করতে পারবে না।
- **`apps/hotel` (Basic Hotel Info):**
  - সিঙ্গেলটন `HotelProfile` মডেল (`id=1`): Villa name, Address, Google location, OpenStreetMap location, Opening hours, **WhatsApp Business number (`+256 200 904000`)**, About (বড় টেক্সট), একাধিক Website/Social links।
  - `GET/PUT/PATCH /api/v1/hotel/` এন্ডপয়েন্ট।
  - `seed_dawa` কমান্ড: ডিফল্ট Owner (`owner@dawavillage.com` / `Owner@12345`), হোটেল প্রোফাইল ও ১৭টি সোশ্যাল লিংক এবং ৬টি রুম (`Aloe`, `Ginger`, `Lemongrass`, `Lavender`, `Mint`, `Rosemary`) সিড করে।
- **`apps/rooms` (Rooms Management):**
  - `Room` মডেল ও `RoomViewSet`: List, Details, Create, Edit, Delete।
  - Availability টগল (`open` / `paused`) — `PATCH /api/v1/rooms/<id>/availability/`।
  - ইমেজ আপলোড — `POST /api/v1/rooms/<id>/upload-image/`।
  - সক্রিয় বুকিং থাকলে রুম ডিলিটে `409 Conflict` সুরক্ষা।
- **`apps/bookings` (Bookings & Double-Booking Prevention):**
  - `Booking` (`source`: `whatsapp` / `manual`, `check_out > check_in` DB CheckConstraint) এবং `BookingRoomNight` (`UniqueConstraint(fields=["room", "night"])`)।
  - `@transaction.atomic` ট্রানজাকশনের মাধ্যমে PostgreSQL লেভেলে ডাবল-বুকিং সম্পূর্ণ প্রতিরোধ।
  - `BookingViewSet`: List, Details, Manual Creation, Update, Delete, Cancel, এবং Available Rooms চেক।
- **`apps/whatsapp` (WhatsApp AI Chatbot + Celery):**
  - `WhatsAppUser`, `WhatsAppMessage`, `ProcessedMessageId` (ডুপ্লিকেট মেসেজ প্রতিরোধ), এবং `WhatsAppTemplate`।
  - Meta WhatsApp Cloud API ইন্টিগ্রেশন, ক্যারousel মেসেজ ও ৭টি AI টুল (`create_booking`, `cancel_booking`, `show_booking_info`, `update_booking`, `show_available_rooms`, `transfer_to_human`, `show_gallery`)।
  - **ডাইনামিক সিঙ্ক:** ড্যাশবোর্ডে `HotelProfile` বা রুমের `open`/`paused` স্ট্যাটাস পরিবর্তন করলে তা সরাসরি WhatsApp AI চ্যাটবটের সিস্টেম প্রম্পট ও টুল স্কিমায় আপডেট হয়।
  - `GET /api/v1/whatsapp/config/` এন্ডপয়েন্ট (ব্যবসায়িক নাম্বার `+256 200 904000`, webhook URL, এবং টোকেন কনফিগারড কিনা তার সেফ স্ট্যাটাস দেখায় — কোনো সিক্রেট এক্সপোজ করে না)।
  - `GET /api/v1/whatsapp/contacts/` এন্ডপয়েন্টে প্রতিটি কন্ট্যাক্টের সর্বশেষ মেসেজ প্রিভিউ, রোল, সময় ও মোট মেসেজ সংখ্যা যোগ করা হয়েছে।
  - `POST /api/v1/whatsapp/send/`-এ Meta API এরর হ্যান্ডলিং ঠিক করা হয়েছে।
  - Meta-compatible `/webhook`, `/privacy`, `/terms` এবং `/api/v1/dashboard/stats/`।
- **API Documentation (`drf-spectacular`):**
  - Swagger UI: `/api/docs/`
  - ReDoc: `/api/redoc/`
  - OpenAPI 3 Schema: `/api/schema/`
  - `spectacular --validate --fail-on-warn` → **0 warnings, 0 errors**।
- **Static Assets:** পুরোনো `static/` থেকে `privacy.html`, `terms.html` এবং `villa_pictures/a1..a8.webp` `backend/static/`-এ সংরক্ষণ করা হয়েছে।

### গ. Frontend — React 19 + TypeScript + Tailwind CSS v4 (`frontend/`)
- **পেজসমূহ:**
  - `LoginPage` (Login / Logout)
  - `DashboardPage` (স্ট্যাটিসটিকস ও কুইক ওভারভিউ)
  - `RoomsPage` & `RoomDetailPage` (List, Details, Create, Edit, `open`/`paused` টগল, Delete)
  - `BookingsPage` & `BookingDetailPage` (List, Details, Manual Creation, Update, Delete)
  - `WhatsAppPage` (`/whatsapp` — স্প্লিট-পেইন চ্যাট ও হিস্ট্রি ইনবক্স, WhatsApp Business number `+256 200 904000` ও API স্ট্যাটাস ব্যাজ, সার্চ, ফুল মেসেজ হিস্ট্রি, **Auto-Bot ON/OFF** টগল, **Clear History**, এবং ম্যানুয়াল রিপ্লাই কম্পোজার)
  - `HotelInfoPage` (বেসিক ইনফো, WhatsApp Business number ও মাল্টিপল সোশ্যাল লিংক এডিট)
  - `AdminsPage` (নতুন অ্যাডমিন যোগ, Owner-only Delete)
  - `ProfilePage` (নিজের নাম, ইমেইল ও পাসওয়ার্ড আপডেট)
- **কম্পোনেন্ট:** `Layout`, নেটিভ `<dialog>` ভিত্তিক `Modal` ও `ConfirmDialog`, `RoomFormModal`, `BookingFormModal`, `StatusBadge`।
- Vite proxy (`/api`, `/media`, `/static`, `/webhook`, `/privacy`, `/terms` → `http://127.0.0.1:8000`) কনফিগার করা হয়েছে।

### ঘ. Docker ও কনফিগারেশন
- `backend/Dockerfile`, `backend/entrypoint.sh`, `backend/.dockerignore`
- `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/.dockerignore`
- `compose.yaml` (`db`, `redis`, `backend`, `celery`, `frontend` — healthchecks ও named volumes সহ)
- `.env.example`, `README.md`, আপডেটেড `.gitignore` (`backend/staticfiles/` ও `backend/media/` ignored)।

### ঙ. ভেরিফিকেশন ও টেস্ট রেজাল্ট (সব পাস)
- `manage.py check` → **0 issues**
- `manage.py makemigrations` (`hotel.0002_hotelprofile_whatsapp_business_number`) → **Applied cleanly**
- `manage.py spectacular --validate --fail-on-warn` → **0 warnings, 0 errors**
- `manage.py test -v 1` → **16/16 passed**
- `frontend`: `npm run build` (`tsc -b && vite build`) → **0 errors (627ms)**
- **Docker Compose (`docker compose up --build -d`):**
  - `celery` কন্টেইনারে মিসিং `packaging>=24.0` প্যাকেজ ফিক্স করে `backend/requirements.txt` আপডেট ও রিবিল্ড করা হয়েছে।
  - ৫টি সার্ভিসই চালু ও সুস্থ: `db` (healthy), `redis` (healthy), `backend` (healthy, `:8000`), `celery` (ready, connected to Redis), `frontend` (healthy, `:3000`)।
- **লাইভ HTTP ও API স্মোক টেস্ট (`http://localhost:3000`):**
  - `/`, `/whatsapp`, `/api/docs/`, `/api/redoc/`, `/api/schema/`, `/privacy`, `/terms` → **200 OK**
  - `/api/v1/whatsapp/config/`, `/api/v1/whatsapp/contacts/`, `/api/v1/hotel/`, `/api/v1/rooms/`, `/api/v1/bookings/`, `/api/v1/dashboard/stats/` → **200 OK**
  - `/api/v1/whatsapp/config/` রেসপন্স: `business_number: "+256 200 904000"`, `credentials_configured: true`, `deepseek_configured: true`, `verify_token_configured: true`।
- অপ্রয়োজনীয় টেম্প ফাইল (`/tmp/mwg_guides.txt`, `/tmp/dawa_schema.yml`) মুছে ফেলা হয়েছে।

---

## ২. কি কি বাকি আছে (Remaining / Pending)

1. **Git Commit করা:**
   - `feat/drf-postgres-migration` ব্রাঞ্চে সব পরিবর্তন এখনো **uncommitted** আছে। `.env` যে untracked/ignored আছে তা নিশ্চিত করে ক্লিন কমিট করতে হবে।
2. **পাবলিক HTTPS Webhook-এর সাথে লাইভ WhatsApp টেস্ট:**
   - Meta Developer Console-এ `https://dawa.manygym.com/webhook` ও `VERIFY_TOKEN` যাচাই করে রিয়েল WhatsApp থেকে একটি মেসেজ পাঠিয়ে `/whatsapp` ইনবক্সে আসা এবং AI রিপ্লাই যাওয়া এন্ড-টু-এন্ড টেস্ট করতে হবে।
3. **প্রোডাকশন সিকিউরিটি হার্ডেনিং:**
   - প্রোডাকশনে `.env`-এ `DJANGO_DEBUG=false`, শক্তিশালী `DJANGO_SECRET_KEY`, শক্তিশালী PostgreSQL পাসওয়ার্ড এবং ডিফল্ট Owner পাসওয়ার্ড (`Owner@12345`) পরিবর্তন করতে হবে।
4. **Browser-এ ভিজ্যুয়াল UI রিভিউ:**
   - `http://localhost:3000` খুলে ড্যাশবোর্ড ও `/whatsapp` ইনবক্স একবার হাতে দেখে নেওয়া।

---

## ৩. আর কিছু লাগবে কিনা (What Else Is Needed / Optional)

### প্রোডাকশন ডিপ্লয়মেন্টের জন্য যা **অবশ্যই লাগবে**
- একটি পাবলিক **Domain + SSL (HTTPS)** (Meta WhatsApp Webhook-এর জন্য বাধ্যতামূলক, যেমন Nginx/Caddy/Cloudflare Tunnel)।
- সঠিক **Meta WhatsApp Cloud API** ক্রেডেনশিয়াল (`.env`-এ `ACCESS_TOKEN`, `PHONE_NUMBER_ID`, `VERIFY_TOKEN`, `PUBLIC_BASE_URL`)।
- সক্রিয় **DeepSeek API Key** (`ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL`, `DEEPSEEK_MODEL`)।
- সার্ভার / VPS যেখানে **Docker & Docker Compose** চলবে (অথবা ম্যানেজড PostgreSQL + Redis)।

### ঐচ্ছিক কিন্তু সুপারিশকৃত উন্নতি (Optional Enhancements)
- **WhatsApp Inbox / Chat History UI:** ব্যাকএন্ডে মেসেজ হিস্ট্রি ও `transfer_to_human` আছে; চাইলে ফ্রন্টএন্ডে একটি চ্যাট ভিউয়ার পেজ যোগ করা যায় যাতে অ্যাডমিনরা কনভারসেশন দেখতে ও রিপ্লাই দিতে পারেন।
- **PostgreSQL অটোমেটেড ব্যাকআপ:** প্রোডাকশনে প্রতিদিন `pg_dump` ব্যাকআপ ক্রন জব।
- **CI/CD (GitHub Actions):** পুশ/PR-এ অটোমেটিক `manage.py test`, `spectacular --validate`, এবং `npm run build` চেক।
- **Error Monitoring / Logging:** প্রোডাকশনে Sentry বা স্ট্রাকচার্ড লগিং।
- **Audit Log:** কোন অ্যাডমিন কখন রুম বা বুকিং পরিবর্তন/ডিলিট করেছে তার রেকর্ড (বিশেষ করে একাধিক অ্যাডমিন থাকলে)।
- **PR ও Merge পরিকল্পনা:** সব টেস্ট শেষে `feat/drf-postgres-migration` ব্রাঞ্চ পুশ করে `main`-এ PR করে মার্জ করা।
