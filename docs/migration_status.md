# Dawa Village — Migration & Backend Upgrade Status Report

**সর্বশেষ আপডেট:** 30 December 2026  
**Branch:** `feat/drf-postgres-migration` (`main` branch ও প্রোডাকশন Meta webhook `https://dawa.manygym.com/webhook` সম্পূর্ণ অক্ষত রাখা হয়েছে)  
**প্রজেক্ট লোকেশন:** `/Users/roni/Desktop/timothy_dawa_village`  
**লাইভ ক্লাউড ডেমো (Vercel + Supabase PostgreSQL):**
- **Frontend Dashboard:** `https://dawa-village-dashboard.vercel.app`
- **Backend API:** `https://dawa-village-api.vercel.app`
- **Swagger UI:** `https://dawa-village-api.vercel.app/api/docs/`
- **ReDoc UI:** `https://dawa-village-api.vercel.app/api/redoc/`

---

## ১. কি কি করা হয়েছে (Completed)

### ক. Git, Skills ও Cloud Architecture
- `main` ব্রাঞ্চ থেকে আলাদা ব্রাঞ্চ `feat/drf-postgres-migration`-এ পুরো প্রজেক্টটি **Django 5.2 + DRF + PostgreSQL + Celery + Redis + React 19 (TypeScript + Tailwind v4) + Docker**-এ রূপান্তর করা হয়েছে।
- প্রজেক্টের বেস্ট প্র্যাকটিসের জন্য ব্যবহার করা স্কিলসমূহ:
  - `django-patterns`, `django-security`, `django-tdd`, `django-celery`, `django-expert`
  - `postgresql-table-design`, `supabase-postgres-best-practices`, `supabase`
  - `docker-compose-patterns`, `docker-build-strategies`
  - `frontend-design`, `vercel-react-best-practices`
- লোকাল PostgreSQL (`dawa_village`) এবং লাইভ **Supabase PostgreSQL (`vskhckntrhffunsjtcjw`)** উভয় ডাটাবেসেই সব মাইগ্রেশন (`whatsapp.0002`, `bookings.0002` সহ) ও সিড ডাটা (`seed_dawa`) প্রয়োগ করা হয়েছে।

### খ. Core Backend Modules (`backend/`)
- **`apps/accounts` (Auth & Single-Owner RBAC):**
  - ইমেইল-ভিত্তিক কাস্টম `AdminUser` মডেল (`owner` / `admin` রোল) + PostgreSQL partial unique constraint (`unique_single_owner`)।
  - SimpleJWT (token rotation + logout blacklist) এবং `GET/PATCH /api/v1/auth/me/` (নিজের নাম, ইমেইল ও `current_password` যাচাইসহ পাসওয়ার্ড আপডেট)।
  - শুধুমাত্র **Owner** অন্য অ্যাডমিন ডিলিট করতে পারবে; কেউ অন্য অ্যাডমিনের তথ্য এডিট করতে পারবে না (`405 Method Not Allowed`)।
- **`apps/hotel` (Basic Hotel Info):**
  - সিঙ্গেলটন `HotelProfile` মডেল (`id=1`, ক্যাশড + ইনস্ট্যান্ট ইনভ্যালিডেশন): Villa name, Address, Google location, OpenStreetMap location, Opening hours, WhatsApp Business number (`+256 200 904000`), About, এবং একাধিক Website/Social links।
- **`apps/rooms` (Rooms, Multi-Image & Active Stays Stats):**
  - `Room` মডেল ও `RoomViewSet`: List, Details, Create, Edit, Delete (`409 Conflict` যদি অ্যাক্টিভ বুকিং থাকে), এবং Availability টগল (`open` / `paused`)।
  - **একাধিক ছবি (Multiple Images):** `POST /api/v1/rooms/<id>/upload-image/` (একসাথে একাধিক ফাইল আপলোড, `.jpg/.jpeg/.png/.webp`, সর্বোচ্চ 5 MB) এবং `POST /api/v1/rooms/<id>/remove-image/`।
  - **`active_bookings_count` ও `is_occupied_today`:** `Africa/Kampala` লোকাল তারিখ (`timezone.localdate()`) অনুযায়ী এক কুয়েরিতে অ্যানোটেট করা (`RoomQuerySet.with_active_stats()`)।
- **`apps/bookings` (Bookings, Calendar View, Active Stays & Notifications):**
  - **ডাবল-বুকিং প্রতিরোধ:** `BookingRoomNight` (`UniqueConstraint(fields=["room", "night"])`) ও `@transaction.atomic`-এর মাধ্যমে রেস-কন্ডিশন ও ডাবল বুকিং সম্পূর্ণ ব্লক।
  - **Calendar Occupancy API (`GET /api/v1/bookings/calendar/`):** মাত্র **২টি SQL কুয়েরিতে** (ক্যাশড) যেকোনো তারিখ রেঞ্জের জন্য কোন দিন কোন রুম `booked` (confirmed), `pending` (`open`), `available`, নাকি `paused` আছে—তার রুম-বাই-ডেট টাইমলাইন, চেক-ইন/চেক-আউট মার্কার এবং ডেইলি সামারি রিটার্ন করে।
  - **Active Stays API (`GET /api/v1/bookings/active-stays/`):** আজ রাতে কারা ভিলায় অবস্থান করছেন (`in_house_stays`), আজ কাদের চেক-ইন (`checking_in_today`), আজ কাদের চেক-আউট (`checking_out_today`), আপকামিং বুকিং সংখ্যা (`upcoming_count`) এবং কনফার্মেশনের অপেক্ষায় থাকা পেন্ডিং বুকিং (`pending_stays`) দেখায়।
  - **Booking Notifications (`BookingNotification` মডেল ও API):** বুকিং তৈরি, আপডেট, কনফার্ম বা ক্যান্সেল হলে অটোমেটিক ইন-অ্যাপ নোটিফিকেশন তৈরি হয়:
    - `GET /api/v1/bookings/notifications/` (`?is_read=`, `?event_type=`, `?booking_id=`)
    - `GET /api/v1/bookings/notifications/unread-count/`
    - `POST /api/v1/bookings/notifications/<id>/mark-read/`
    - `POST /api/v1/bookings/notifications/mark-all-read/`
  - **Dashboard Income & Analytics Reports:** `GET /api/v1/dashboard/stats/`, `GET /api/v1/dashboard/reports/?days=30|90|365|all`, এবং CSV এক্সপোর্ট (`GET /api/v1/dashboard/reports/export/`)।

### গ. Boss-এর `main` Branch (`727dfd7`) আপডেট পোর্ট ও WhatsApp AI উন্নতি
- **`POST /send_template_message` (এবং `/api/v1/whatsapp/templates/send/`, `/api/v1/whatsapp/send-template-message/`):**
  - ফোন নাম্বার নরমালাইজেশন ও E.164 ভ্যালিডেশন (`main` ব্রাঞ্চের `UnboundLocalError` বাগ ফিক্স করে ইনভ্যালিড নাম্বারে `400 Bad Request` রিটার্ন করে)।
  - `0-parameter` ও `multi-parameter` উভয় ধরনের Meta টেমপ্লেট সাপোর্ট, অটো কন্ট্যাক্ট তৈরি, চ্যাট হিস্ট্রিতে সংরক্ষণ, `unread_message_count = 0` রিসেট এবং `auto_bot_reply = false` সেট।
- **`GET /total_unread_messages` (এবং `/api/v1/whatsapp/total-unread-messages/`, `/api/v1/whatsapp/unread-count/`):**
  - মোট আনরিড WhatsApp মেসেজ, কয়টি কন্ট্যাক্টে আনরিড মেসেজ আছে (`contacts_with_unread`), এবং আনরিড বুকিং নোটিফিকেশন সংখ্যা (`unread_booking_notifications`) ক্যাশসহ রিটার্ন করে।
- **Incoming Messages Feed (`GET /api/v1/whatsapp/incoming-messages/`):**
  - গেস্টদের পাঠানো ইনকামিং মেসেজগুলোর (`role="user"`) পেজিনেটেড ফিড (`?unread_only=true&wp_number=`), `select_related("user")` সহ।
  - Meta ব্যাচড ওয়েবহুক পেলোডের সব মেসেজ প্রসেস এবং অ্যাটমিক `F("unread_message_count") + 1` ইনক্রিমেন্ট।
- **Full Chat & AI Memory Reset (`POST /api/v1/whatsapp/contacts/<wp_number>/reset/` ও `DELETE .../messages/`):**
  - PostgreSQL মেসেজ হিস্ট্রি ক্লিয়ার করার পাশাপাশি **Redis-এ থাকা AI কনভারসেশন মেমোরি (`dawa_wa:data:<wp_number>`)** ও আনরিড কাউন্ট রিসেট করে এবং চাইলে `auto_bot_reply = true` পুনরায় চালু করে।
  - এছাড়াও `?mark_read=false` পোলিং সাপোর্ট, `POST .../mark-read/` এবং `POST /api/v1/whatsapp/contacts/mark-all-read/` যোগ করা হয়েছে।
- **WhatsApp Admin Booking Alert (`BOOKING_NOTIFY_NUMBER`):**
  - AI বট নতুন বুকিং তৈরি করলেই `.env`-এ সেট করা `BOOKING_NOTIFY_NUMBER`-এ Meta টেমপ্লেট (`BOOKING_NOTIFY_TEMPLATE_NAME`, ডিফল্ট `dawa_booking_notification`) পাঠায়।
- **AI `check_out` অথবা `nights` সাপোর্ট + রুমের ছবি:**
  - গেস্ট চেক-আউট তারিখ অথবা কত রাত (`nights`) থাকবেন—যেকোনো একটি বললেই AI বট বুকিং সম্পন্ন করতে পারে এবং রুম সাজেস্ট বা গ্যালারি চাইলে রুমের ছবি পাঠায়।

### ঘ. ORM N+1 এলিমিনেশন, ইনডেক্সিং ও ক্যাশিং (`backend/config/cache_utils.py`)
- **Zero N+1 Queries:** `Booking.objects.with_related()`-এ `select_related("booked_by_user", "created_by_admin")` এবং `Prefetch("rooms", queryset=Room.objects.with_active_stats())` ব্যবহার করায় নেস্টেড রুম সিরিয়ালাইজেশনে কোনো অতিরিক্ত কুয়েরি চলে না (`CaptureQueriesContext` দিয়ে টেস্টে প্রমাণিত)।
- **Single-Query Aggregations & Batch Fetch:** `DashboardStatsView`, `DashboardReportsView`, এবং `resolve_rooms()` এক কুয়েরিতে রূপান্তরিত।
- **PostgreSQL B-tree Indexes:** বুকিং তারিখ/স্ট্যাটাস, নোটিফিকেশন (`is_read, -created_at`), রুম বুকিং স্ট্যাটাস ও WhatsApp আনরিড/রোল কুয়েরির জন্য নতুন কম্পোজিট ইনডেক্স যোগ করা হয়েছে।
- **Fault-Tolerant O(1) Namespace Caching:** Redis (`RedisCache`) ও `LocMemCache` ফলব্যাকসহ `rooms`, `bookings`, `whatsapp`, `hotel` নেমস্পেস ক্যাশিং—যেকোনো রাইট অপারেশনে সাথে সাথে স্বয়ংক্রিয়ভাবে ক্যাশ ইনভ্যালিডেট হয়।

### ঙ. API Documentation ও Automated Test Suite
- **Interactive Docs:** Swagger UI (`/api/docs/`), **ReDoc (`/api/redoc/`)**, OpenAPI 3 Schema (`/api/schema/`)।
- **Markdown Docs:** সম্পূর্ণ এপিআই, ফিল্ড ও এজ-কেস রেফারেন্স [api_reference.md](file:///Users/roni/Desktop/timothy_dawa_village/docs/api_reference.md)-এ এবং প্রজেক্ট ওভারভিউ [project_overview.md](file:///Users/roni/Desktop/timothy_dawa_village/docs/project_overview.md)-এ আপডেট করা আছে।
- **ভেরিফিকেশন ফলাফল:**
  - `manage.py check` → **0 issues**
  - `manage.py spectacular --validate --fail-on-warn` → **0 warnings, 0 errors**
  - `manage.py test -v 2` → **29/29 tests PASSED** (RBAC, মাল্টি-থ্রেডেড ডাবল-বুকিং লক, ক্যালেন্ডার, অ্যাক্টিভ স্টে, নোটিফিকেশন, টেমপ্লেট মেসেজ, আনরিড কাউন্ট, রিসেট, N+1 কুয়েরি চেক, ক্যাশ হিট `0-query` চেক ও ReDoc টেস্ট সহ)।

---

## ২. এখন কি কি বাকি আছে (Remaining / Next Steps)

1. **নতুন Backend কমিটটি GitHub-এ Push ও Vercel Redeploy:**
   - লোকাল `feat/drf-postgres-migration` ব্রাঞ্চে সব ব্যাকএন্ড কাজ কমিট করা আছে এবং লাইভ Supabase ডাটাবেসও মাইগ্রেট করা হয়েছে। আপনি `git push` করলেই `dawa-village-api.vercel.app`-এ নতুন এন্ডপয়েন্টগুলো লাইভ ডিপ্লয় করে দেওয়া যাবে।
2. **Frontend UI-তে নতুন Backend API গুলো যুক্ত করা (যখন আপনি বলবেন):**
   - আপনার নির্দেশনা অনুযায়ী সর্বশেষ ধাপে ফ্রন্টএন্ডে কোনো হাত দেওয়া হয়নি। আপনি বললে ফ্রন্টএন্ডে নিচের UI গুলো যুক্ত করা যাবে:
     - **Calendar View পেজ/ট্যাব** (`/api/v1/bookings/calendar/`)
     - **Booking Notification Bell / Drawer** (`/api/v1/bookings/notifications/`)
     - **Active Stays সামারি কার্ড** (`/api/v1/bookings/active-stays/`)
     - **WhatsApp Inbox-এ Global Unread Badge, Reset AI/Chat বাটন এবং Send Template Modal** (`/total_unread_messages`, `/reset/`, `/send_template_message`)
3. **চূড়ান্ত Production Cutover (যখন বস অনুমোদন দেবেন):**
   - বসের রিভিউ শেষে প্রোডাকশন সার্ভারে নতুন স্ট্যাক তুলে Meta Webhook URL সুইচ করা এবং ডিফল্ট Owner পাসওয়ার্ড (`Owner@12345`) পরিবর্তন করা।
