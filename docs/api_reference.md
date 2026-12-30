# Dawa Village — Complete API, Field & Edge-Case Reference

**Base URL (Docker):** `http://localhost:3000` (proxies to Django `:8000`)  
**Direct Backend URL:** `http://localhost:8000`  
**Live Cloud Dashboard (Vercel):** `https://dawa-village-dashboard.vercel.app`  
**Live Cloud Backend API (Vercel):** `https://dawa-village-api.vercel.app`  
**Interactive Swagger UI:** `/api/docs/` (`https://dawa-village-api.vercel.app/api/docs/`)  
**ReDoc Documentation:** `/api/redoc/` (`https://dawa-village-api.vercel.app/api/redoc/`)  
**Raw OpenAPI 3 Schema:** `/api/schema/`

> **Authentication:** All `/api/v1/*` endpoints (except `/api/v1/auth/login/` and `/api/v1/auth/refresh/`) require a JWT Bearer token:  
> `Authorization: Bearer <access_token>`

---

## 1. Auth API (`/api/v1/auth/`)

### `POST /api/v1/auth/login/`
Authenticates an owner or admin account and returns JWT tokens plus user info.
- **Request fields:**
  - `email` (`string`, required): Account email (case-insensitive).
  - `password` (`string`, required): Account password.
- **Response (`200 OK`):**
  - `access` (`string`): Short-lived access token (2 hours).
  - `refresh` (`string`): Refresh token (7 days, rotated on use).
  - `user` (`object`): `{ id, name, email, role ("owner"|"admin"), is_active, created_at, updated_at }`.
- **Errors:** `401 Unauthorized` if email/password is invalid or account is inactive.

### `POST /api/v1/auth/refresh/`
Rotates a valid refresh token and returns a fresh `access` + `refresh` pair. Old refresh token is blacklisted.
- **Request fields:** `refresh` (`string`, required).
- **Errors:** `401 Unauthorized` if token is expired, invalid, or already blacklisted.

### `POST /api/v1/auth/logout/`
Blacklists the provided refresh token so it cannot be reused.
- **Request fields:** `refresh` (`string`, required).
- **Response (`200 OK`):** `{ "detail": "Logged out successfully." }`.

### `GET /api/v1/auth/me/` & `PATCH /api/v1/auth/me/`
Read or update **your own** profile (name, email, password). Nobody can edit another admin's account.
- **Editable fields (`PATCH`):**
  - `name` (`string`, optional): Display name.
  - `email` (`string`, optional): New unique email (case-insensitive check).
  - `current_password` (`string`, **required if changing `password`**): Verified against existing hash.
  - `password` (`string`, optional): New password (validated by Django password validators).
- **Behavior:** Changing `name`/`email`/`password` updates only the logged-in user; `role` cannot be changed here.
- **Errors:** `400 Bad Request` on missing/wrong `current_password`, weak password, or duplicate email.

---

## 2. Admins API (`/api/v1/admins/`)

> **Strict Single-Owner RBAC:** PostgreSQL partial unique constraint (`unique_single_owner`) guarantees strictly **one** `owner` account.
> - **Owner** can list, create, and **delete** any `admin` (cannot edit anyone, cannot delete self).
> - **Admin** can list and create new `admin` accounts, and perform all hotel/room/booking/WhatsApp operations, but **cannot delete** any admin (`403 Forbidden`) and **cannot edit** any admin (`405 Method Not Allowed`).

### `GET /api/v1/admins/`
Lists all owner/admin accounts (paginated). Supports `?search=` (name/email).

### `POST /api/v1/admins/`
Creates a new `admin` account (`role` is always forced to `"admin"`).
- **Request fields:**
  - `name` (`string`, required): Full name.
  - `email` (`string`, required): Unique email (case-insensitive).
  - `password` (`string`, required): Password meeting security rules.
- **Response (`201 Created`):** Created admin object (password is never returned).

### `GET /api/v1/admins/<id>/`
Returns details of a single admin/owner account.

### `DELETE /api/v1/admins/<id>/`
- **Owner only:** Permanently deletes the target `admin` account.
- **Errors:**
  - `403 Forbidden` if called by an `admin`.
  - `400 Bad Request` if attempting to delete the `owner` account.

### `PUT` / `PATCH /api/v1/admins/<id>/`
Intentionally disabled (`405 Method Not Allowed`). Users update their own details only via `PATCH /api/v1/auth/me/`.

---

## 3. Hotel Info API (`/api/v1/hotel/`)

Singleton villa profile (`id=1`). **Any update immediately syncs into the WhatsApp AI concierge system prompt.**

### `GET /api/v1/hotel/` & `PUT/PATCH /api/v1/hotel/`
- **Fields:**
  - `villa_name` (`string`, required): Property name shown in dashboard & AI greetings.
  - `address` (`string`): Physical address in Kampala.
  - `google_location` (`string`): Google Maps link/string shared by the bot.
  - `openstreetmap_location` (`string`): OpenStreetMap link/string shared by the bot.
  - `opening_hours` (`string`): Operating hours text.
  - `whatsapp_business_number` (`string`): Official WhatsApp Business number (default: `+256 200 904000`). Shown in the WhatsApp Inbox header and injected into the AI prompt.
  - `about` (`text`): Long description of Dawa Village used by the AI concierge for guest questions.
  - `social_links` (`string[]`): Array of website/social profile URLs (blank values rejected with `400`).
  - `updated_at` (`datetime`, read-only): Last update timestamp.

---

## 4. Rooms API (`/api/v1/rooms/`)

Manages suites, pricing, availability (`open` / `paused`), **live stay timelines & exact free-date windows**, and **multiple photos**.

### `GET /api/v1/rooms/`
Lists all rooms (paginated) with complete live occupancy, current stay duration, departure date, and next free date in **2 SQL queries** (zero N+1).
- **Query filters:**
  - `?availability_status=open|paused`
  - `?live_status=available|occupied|pending_occupied|paused`
  - `?is_occupied_today=true|false`
  - `?available_on=YYYY-MM-DD` (returns open rooms free on that specific night)
  - `?floor=ground_floor|first_floor`, `?is_bookable=true|false`, `?search=`, `?ordering=`.

### `POST /api/v1/rooms/`
Creates a new room.
- **Editable fields:**
  - `room_name` (`string`, required, unique case-insensitive): Suite name (e.g., `"Rosemary"`).
  - `floor` (`string`, required): `"ground_floor"` or `"first_floor"`.
  - `description` (`string`, optional): Suite amenities and notes.
  - `price_per_night` (`decimal | null`, optional): Must be `>= 0`. Negative values return `400`.
  - `max_guests` (`integer`, required): Must be `>= 1`. Used to enforce booking capacity.
  - `availability_status` (`"open" | "paused"`, optional): Maps directly to `is_bookable`. Pausing hides the room from new bookings and the WhatsApp AI tool enum immediately.
  - `is_bookable` (`boolean`, optional): Whether the room accepts new bookings.
  - `is_active` (`boolean`, optional, default `true`): Soft visibility flag.
  - `images` (`string[]`, optional): Array of photo URLs (supports multiple photos).
- **Read-only live availability & stay timeline fields (returned on every Room object):**
  - `live_status` (`"available" | "occupied" | "pending_occupied" | "paused"`): Real-time operational status for tonight (`Africa/Kampala`).
  - `active_bookings_count` (`integer`): Count of distinct non-cancelled bookings occupying nights `>= today`.
  - `is_occupied_today` (`boolean`): Whether this room has an active non-cancelled guest stay tonight.
  - `is_free_today` (`boolean`): `true` when `is_bookable=true` and `is_occupied_today=false`.
  - `available_from` (`YYYY-MM-DD | null`): Exact date from which the room is free for a new check-in (`today` if free tonight; automatically walks contiguous back-to-back bookings so if Guest A leaves Jan 4 and Guest B already booked Jan 4–7, `available_from` is `"2027-01-07"`; `null` if room is `paused`).
  - `next_unoccupied_date` (`YYYY-MM-DD`): Exact date when contiguous occupied nights end (even if room is `paused`).
  - `free_until` (`YYYY-MM-DD | null`): Next upcoming booking's `check_in` after `available_from` (`null` if free indefinitely or `paused`).
  - `free_nights_window` (`integer | null`): Number of consecutive free nights between `available_from` and `free_until` (`null` if open-ended or `paused`).
  - `current_stay` (`object | null`): Present when occupied tonight:
    - `booking_id`, `guest_name`, `contact_number`, `status`, `is_pending`, `source`
    - `booked_at` (ISO local timestamp when booked) & `booked_date` (`YYYY-MM-DD` date when booked)
    - `check_in` (`YYYY-MM-DD` stay start) & `check_out` (`YYYY-MM-DD` departure date)
    - `total_nights` (total stay length), `nights_stayed` (nights completed so far), `stay_day_number` (current day of stay, e.g. Day 3 of 4), `nights_remaining` (nights left until departure)
    - `adults`, `children`
  - `checking_out_today` (`object | null`): Guest stay whose `check_out == today` (departing this morning).
  - `next_booking` (`object | null`): Next upcoming reservation starting after `today` (includes `starts_in_days`, `booked_at`, `booked_date`, `check_in`, `check_out`, `total_nights`).
  - `upcoming_bookings` (`object[]`): Up to 6 chronological active/upcoming stays on this room.

### `GET /api/v1/rooms/availability/?check_in=YYYY-MM-DD&check_out=YYYY-MM-DD&nights=&floor=&live_status=`
Dedicated cached Room Availability Board endpoint:
- Returns `today`, `requested_check_in`, `requested_check_out`, `requested_nights`, `summary` (`rooms_total`, `rooms_open`, `rooms_paused`, `rooms_occupied_today`, `rooms_confirmed_today`, `rooms_pending_today`, `rooms_available_today`, `rooms_checking_in_today`, `rooms_checking_out_today`, `rooms_available_for_requested_dates`), and `rooms[]`.
- Each item in `rooms[]` includes all `Room` timeline fields plus `is_available_for_requested_dates` (`boolean`), `unavailable_reason` (`"paused" | "date_conflict" | null`), and `conflicting_bookings` (`RoomStaySummary[]`).

### `GET /api/v1/rooms/<id>/` | `PATCH/PUT /api/v1/rooms/<id>/`
Retrieve or update a single room.

### `PATCH /api/v1/rooms/<id>/availability/`
Quickly toggles a room between `open` and `paused`.
- **Request fields:** `availability_status` (`"open" | "paused"`) OR `is_bookable` (`boolean`).
- **Behavior:** When set to `"paused"`, guests can no longer book this room manually or via WhatsApp AI. Existing bookings remain intact.

### `POST /api/v1/rooms/<id>/upload-image/`
Uploads **one or multiple** photos (`multipart/form-data`).
- **Fields:**
  - `images` (one or more files) OR `image` (single file, backwards-compatible).
- **Validation:** Only `.jpg`, `.jpeg`, `.png`, `.webp` allowed; **max 5 MB per file**. All files are validated before saving any.
- **Behavior:** Stores files under `MEDIA_ROOT/room_images/`, appends URLs to `room.images`, and returns the updated room object.

### `POST /api/v1/rooms/<id>/remove-image/`
Removes a specific photo from a room and deletes the local file from disk if it was uploaded locally (path-traversal safe).
- **Request fields:** `image_url` (`string`, required).
- **Errors:** `404 Not Found` if `image_url` is not attached to the room.

### `DELETE /api/v1/rooms/<id>/`
Deletes a room.
- **Protection:** Returns `409 Conflict` if the room has any active (non-cancelled) `BookingRoomNight` locks. Cancel/delete those bookings first, or pause the room instead.

---

## 5. Bookings API (`/api/v1/bookings/`)

Manages both WhatsApp AI bookings and manual dashboard bookings. **Double-booking prevention** is enforced atomically inside PostgreSQL via `BookingRoomNight` (`UniqueConstraint(fields=["room", "night"])`).

### `GET /api/v1/bookings/`
Lists bookings (paginated). Supports `?status=open|confirmed|cancelled`, `?source=whatsapp|manual`, `?search=` (ID, guest name, contact number), `?ordering=`.

### `GET /api/v1/bookings/available-rooms/?check_in=YYYY-MM-DD&check_out=YYYY-MM-DD`
Returns all `open`, active rooms not locked on any night in `[check_in, check_out)`. Optional `exclude_booking_id` when editing an existing booking.
- **Validation:** Rejects past `check_in` dates and `check_out <= check_in` with `400`.

### `POST /api/v1/bookings/`
Creates a manual booking (`source` is automatically `"manual"` and `created_by_admin` is recorded).
- **Fields:**
  - `guest_name` (`string`, required): Guest full name.
  - `contact_number` (`string`, required): Guest phone/WhatsApp number.
  - `check_in` (`date`, required, `YYYY-MM-DD`): Must not be in the past.
  - `check_out` (`date`, required, `YYYY-MM-DD`): Must be strictly after `check_in`.
  - `adults` (`integer`, required): Must be `>= 1`.
  - `children` (`integer`, optional, default `0`): Must be `>= 0`.
  - `room_ids` (`int[]`, required): One or more open room IDs (automatically deduplicated).
  - `special_requests`, `dining_preferences`, `allergies` (`string`, optional).
  - `status` (`"open" | "confirmed" | "cancelled"`, optional, default `"open"`).
- **Read-only computed fields:** `id` (8-char uppercase hex), `nights`, `total_price` (`sum(room.price_per_night) * nights`), `room_names`, `rooms`, `source`, `created_at`, `updated_at`.
- **Edge cases enforced (`400 Bad Request` / conflict):**
  - Past `check_in` or `check_out <= check_in`
  - `adults < 1` or `children < 0`
  - `adults + children > sum(room.max_guests)` (combined room capacity exceeded)
  - Any selected room is `paused` or missing
  - Double booking / overlapping night conflict (race-condition safe via PostgreSQL constraint)
  - Back-to-back stays (guest A checks out on day 2, guest B checks in on day 2) are **allowed**.

### `GET /api/v1/bookings/<id>/` | `PATCH/PUT /api/v1/bookings/<id>/`
Retrieves or updates a booking. Changing dates, rooms, or status releases old `BookingRoomNight` locks and atomically acquires new ones inside a DB transaction (recalculating `total_price`). Conflicts roll back completely.

### `POST /api/v1/bookings/<id>/cancel/`
Sets booking `status` to `"cancelled"` and releases all `BookingRoomNight` locks so the rooms become immediately bookable again. **Idempotent** (safe to call on an already-cancelled booking).

### `DELETE /api/v1/bookings/<id>/`
Permanently deletes the booking and cascades deletion of its `BookingRoomNight` locks.

### `GET /api/v1/bookings/calendar/`
Returns a complete room-by-date occupancy matrix and day-by-day calendar summary in **2 SQL queries** (cached with automatic invalidation on any room or booking change).
- **Query parameters:**
  - `start_date` (`YYYY-MM-DD`, optional): Defaults to 1st day of current month (`Africa/Kampala`).
  - `end_date` (`YYYY-MM-DD`, optional): Inclusive end date; defaults to `start_date + 30 days` (max `366` days).
  - `room_id` (`integer`, optional): Filter calendar to one room.
  - `floor` (`"ground_floor" | "first_floor"`, optional): Filter rooms by floor.
  - `status` (`"open" | "pending" | "confirmed" | "cancelled"`, optional): Note that `"open"` = **pending confirmation** (`"pending"` is accepted as an alias for `"open"`).
  - `include_cancelled` (`boolean`, optional, default `false`).
- **Response (`200 OK`):**
  - `start_date`, `end_date`, `today`, `total_days`
  - `summary`: `{ total_rooms, open_rooms, paused_rooms, overlapping_bookings_total, confirmed_bookings, pending_bookings, cancelled_bookings, occupied_room_nights, confirmed_room_nights, pending_room_nights, available_room_nights, paused_room_nights, occupancy_rate }`
  - `rooms[]`: Per-room timeline containing room metadata (`active_bookings_count`, `is_occupied_today`), `bookings[]` (`is_pending`), and `days[]` (`date`, `state` in `"booked" | "pending" | "available" | "paused"`, `booking_id`, `guest_name`, `booking_status`, `is_check_in`, `is_check_out`, `check_out_booking_id`).
  - `days[]`: Per-date grid summary (`booked_rooms_count`, `pending_rooms_count`, `available_rooms_count`, `paused_rooms_count`, `check_ins_count`, `check_outs_count`, `entries[]`).

### `GET /api/v1/bookings/active-stays/`
Inspects active stays relative to today (`Africa/Kampala`):
- `in_house_count` & `in_house_stays`: Guests currently staying tonight (`check_in <= today < check_out`).
- `checking_in_today_count` & `checking_in_today`: Arrivals today (`check_in == today`).
- `checking_out_today_count` & `checking_out_today`: Departures today (`check_out == today`).
- `upcoming_count`: Future non-cancelled stays (`check_in > today`).
- `pending_confirmation_count` & `pending_stays`: Non-cancelled `open` (pending) bookings with `check_out > today`.
- *(Note: On `/api/v1/rooms/`, each room also exposes `active_bookings_count` [distinct non-cancelled bookings occupying nights `>= today`] and `is_occupied_today` [boolean whether occupied tonight].)*

### `GET /api/v1/bookings/notifications/` & Notification Actions
In-app booking activity notifications (`booking_created`, `booking_updated`, `booking_confirmed`, `booking_cancelled`), automatically recorded whenever bookings are created, modified, confirmed, or cancelled.
- `GET /api/v1/bookings/notifications/`: Paginated list. Filters: `?is_read=true|false`, `?event_type=`, `?booking_id=`, `?search=`.
- `GET /api/v1/bookings/notifications/unread-count/`: Returns `{ "unread_count": <int> }`.
- `POST /api/v1/bookings/notifications/<id>/mark-read/`: Marks a single notification read.
- `POST /api/v1/bookings/notifications/mark-all-read/`: Marks all unread notifications read in a single bulk SQL `UPDATE`.
- **WhatsApp Admin Booking Alert (`BOOKING_NOTIFY_NUMBER`):** When `BOOKING_NOTIFY_NUMBER` is set in `.env`, every new WhatsApp AI booking also sends the Meta template (`BOOKING_NOTIFY_TEMPLATE_NAME`, default `"dawa_booking_notification"`) with all 7 booking parameters (`guest_name`, `contact_number`, `check_in`, `check_out`, `adults`, `children`, `rooms`).

---

## 6. Dashboard API (`/api/v1/dashboard/`)

### `GET /api/v1/dashboard/stats/`
Returns cached Home dashboard KPIs plus the complete **per-room live availability board**:
- Counts: `rooms_total`, `rooms_open`, `rooms_paused`, `rooms_occupied_today`, `rooms_available_today`, `bookings_total`, `bookings_open`, `bookings_confirmed`, `bookings_cancelled`, `in_house_stays`, `checking_in_today_count`, `checking_out_today_count`, `unread_booking_notifications`, `total_revenue`, `whatsapp_contacts`, `unread_messages`.
- `room_availability`: Full array of active rooms with `live_status`, `available_from`, `free_until`, `free_nights_window`, `current_stay` (`booked_date`, `check_in`, `check_out`, `total_nights`, `nights_stayed`, `nights_remaining`), `checking_out_today`, `next_booking`, and `upcoming_bookings`.
- `upcoming_check_ins` (next 6) and `recent_bookings` (latest 8).

### `GET /api/v1/dashboard/reports/?days=30|90|365|all`
Returns analytics and income report data for the selected time window:
- `total_revenue`, `confirmed_revenue`, `open_revenue`
- `bookings_total`, `bookings_confirmed`, `bookings_open`, `bookings_cancelled`, `cancellation_rate`
- `average_booking_value`, `average_nights`, `total_room_nights`, `occupancy_rate`
- `trend`: period-by-period income, bookings, and cancelled counts
- `by_source`: `whatsapp` vs `manual` count and revenue
- `room_performance`: per-room bookings, nights booked, and estimated income

### `GET /api/v1/dashboard/reports/export/?days=30|90|365|all&status=&source=`
Downloads a formatted CSV financial and booking report with a summary total row (excluding cancelled bookings).

---

## 7. WhatsApp & AI Chatbot API (`/api/v1/whatsapp/` & root Meta routes)

### `GET /webhook` & `POST /webhook` (also at `/api/v1/whatsapp/webhook/`)
Public Meta Cloud API webhook (no JWT required).
- `GET`: Verifies `hub.mode=subscribe` & `hub.verify_token == VERIFY_TOKEN`, echoes `hub.challenge` (`200`), otherwise `403`.
- `POST`: Deduplicates message IDs via `ProcessedMessageId`, stores guest contact & message in PostgreSQL, downloads any media, and if `auto_bot_reply=true`, dispatches `process_webhook.delay(data)` to Celery.

### `GET /api/v1/whatsapp/config/`
Returns safe, non-secret WhatsApp & AI status (used by the `/whatsapp` Inbox UI):
- `business_number` (`+256 200 904000`)
- `graph_version` (`v27.0`)
- `webhook_url` (`https://<PUBLIC_BASE_URL>/webhook`)
- `credentials_configured` (`boolean`)
- `deepseek_configured` (`boolean`)
- `verify_token_configured` (`boolean`)

### `GET /api/v1/whatsapp/contacts/`
Lists all WhatsApp guest conversations (paginated, searchable by `wp_name` or `wp_number`), ordered by latest activity.
- **Fields:** `id`, `wp_name`, `wp_number`, `unread_message_count`, `auto_bot_reply`, `last_user_message_datetime`, `last_message_preview`, `last_message_role`, `last_message_at`, `messages_count`.

### `GET /api/v1/whatsapp/contacts/<wp_number>/messages/?mark_read=true|false`
Returns full chronological message history (`id`, `role` (`"user"|"bot"|"admin"`), `content`, `created_at`). By default (`mark_read=true`), resets `unread_message_count` to `0`; pass `?mark_read=false` for background polling without resetting unread counts.

### `GET /api/v1/whatsapp/incoming-messages/?unread_only=true|false&wp_number=`
Paginated feed of incoming guest WhatsApp messages (`role="user"`) across all contacts, optimized with `select_related("user")` (zero N+1). Includes `wp_number`, `wp_name`, `unread_message_count`, `auto_bot_reply`, `content`, and `created_at`.

### `GET /api/v1/whatsapp/total-unread-messages/` (aliases: `/api/v1/whatsapp/unread-count/` and `/total_unread_messages`)
Returns `{ "total_unread_messages": <int>, "contacts_with_unread": <int>, "unread_booking_notifications": <int> }`. Cached and automatically invalidated on any inbound message, read action, or booking notification.

### `POST /api/v1/whatsapp/contacts/<wp_number>/mark-read/` & `POST /api/v1/whatsapp/contacts/mark-all-read/`
Explicitly resets `unread_message_count = 0` for a single contact or across all contacts without fetching message history.

### `POST /api/v1/whatsapp/contacts/<wp_number>/reset/`
Full conversation & AI memory reset for a contact:
- Clears the AI bot's Redis conversation state (`dawa_wa:data:<wp_number>`).
- Resets `unread_message_count = 0`.
- Optional body flags: `clear_messages` (`boolean`, default `true`) and `reset_auto_bot` (`boolean`, default `true`).

### `DELETE /api/v1/whatsapp/contacts/<wp_number>/messages/`
Clears all stored messages for that contact, clears Redis AI conversation memory (`dawa_wa:data:<wp_number>`), and resets `unread_message_count` to `0`.

### `GET/POST /api/v1/whatsapp/contacts/<wp_number>/auto-bot/`
Reads or toggles AI concierge auto-reply for a contact (`POST` body: `{ "action": "on" | "off" }`). Returns `404` if contact doesn't exist.

### `POST /api/v1/whatsapp/send/`
Sends a WhatsApp message from the staff dashboard (supports `multipart/form-data` for media or JSON for text).
- **Fields:** `wp_number` (required), `message_type` (`"text"|"media"`), `message`, optional `media_type` (`"image"|"video"|"audio"|"document"`) + `media` file.
- **Behavior:** Checks Meta Graph API response; on success, stores the message with `role="admin"` and sets `auto_bot_reply=false` so the bot won't interrupt the human staff member. On upstream error, returns `502` (or Graph status code) without storing a fake message.

### `GET /api/v1/whatsapp/contacts/<wp_number>/last-message-timeframe/?timeframe_minutes=5`
Checks whether the guest sent a message within the specified minutes window (useful for Meta's 24-hour customer-care window).

### `GET/POST /api/v1/whatsapp/templates/` & `POST /api/v1/whatsapp/templates/send/` (aliases: `/api/v1/whatsapp/send-template-message/` and `/send_template_message`)
Manages approved WhatsApp message templates and sends template messages via Meta Cloud API (100% backwards-compatible with `main` branch `/send_template_message`).
- **`POST` Request fields (`SendTemplateMessage`):**
  - `wp_number` (`string`, required): Recipient WhatsApp phone number (e.g., `"+256 700 123456"` or `"256700123456"`). Automatically normalized (strips spaces, `+`, parentheses, dashes) and validated as 7–15 E.164 digits (`400 Bad Request` if invalid).
  - `template_name` (`string`, required): Approved Meta WhatsApp template name (e.g., `"hello_world"`, `"dawa_booking_notification"`).
  - `language_code` (`string`, optional, default `"en"`): Meta language code (e.g., `"en"`, `"en_US"`).
  - `template_parameters` (`string[]`, optional, default `[]`): Ordered body text variable values. Supports both 0-parameter templates (omits empty `components` block cleanly) and multi-parameter templates.
- **Behavior & Response (`200 OK`):**
  - Calls Meta Graph API `/messages` with `type: "template"`.
  - Automatically creates the `WhatsAppUser` if not yet in DB, stores the outbound template record in chat history (`role="admin"`), resets `unread_message_count = 0`, and sets `auto_bot_reply = false`.
  - Returns `{ "status": "sent", "wp_number": "<normalized>", "template_name": "<name>", "response": { ... } }`, or upstream Graph error (`502` / Graph HTTP status) without storing a fake history item if sending fails.

### AI Concierge Tool Enhancements (`apps/whatsapp/services/ai_agent.py` & `tasks.py`)
- **`check_out` OR `nights` Booking Flow:** Guests chatting on WhatsApp can specify either an explicit `check_out` date (`YYYY-MM-DD`) **or** `nights` (`integer >= 1`, automatically computing `check_out = check_in + nights`).
- **Room Gallery & Photo Replies:** Supports `show_gallery` and room photo cards whenever guests ask to see room images or recommendations.
- **Admin WhatsApp Booking Alert (`BOOKING_NOTIFY_NUMBER`):** Whenever the AI creates a booking and `BOOKING_NOTIFY_NUMBER` is configured, sends Meta template `BOOKING_NOTIFY_TEMPLATE_NAME` (default `"dawa_booking_notification"`) with all 7 booking parameters + creates an in-app `BookingNotification`.

### `GET /privacy` & `GET /terms`
Static legal pages required by Meta App Review.

---

## 8. Edge-Case & Performance Optimization Summary

| Area | Edge Case / Optimization | Status |
|---|---|---|
| Auth / RBAC | Strictly 1 owner enforced at DB level (`unique_single_owner`) | Enforced & Tested |
| Auth / RBAC | Owner cannot edit other admins (`405`) or delete owner (`400`) | Enforced & Tested |
| Auth / RBAC | Admin cannot delete any admin (`403`) | Enforced & Tested |
| Auth / RBAC | Password change requires `current_password`; duplicate email rejected | Enforced & Tested |
| Auth / RBAC | Logout blacklists refresh token; invalid token returns `401` | Enforced & Tested |
| Rooms | Case-insensitive duplicate name rejected | Enforced & Tested |
| Rooms | Negative price & `max_guests < 1` rejected | Enforced & Tested |
| Rooms | Multiple image upload (`images`) with live UI preview & 5 MB / format check | Enforced & Tested |
| Rooms | Safe local image removal (`remove-image`, path-traversal safe) | Enforced & Tested |
| Rooms | Delete room with active bookings blocked (`409 Conflict`) | Enforced & Tested |
| Rooms / Stays | `active_bookings_count` & `is_occupied_today` use `Africa/Kampala` `localdate()` | Enforced & Tested |
| Bookings | Race-condition double booking blocked by PostgreSQL `UniqueConstraint` | Enforced & Tested |
| Bookings | Past `check_in`, `check_out <= check_in`, `adults < 1`, `children < 0` rejected | Enforced & Tested |
| Bookings | Guest count exceeding combined room `max_guests` rejected | Enforced & Tested |
| Bookings | Paused rooms rejected for new bookings & hidden from AI tool enum | Enforced & Tested |
| Bookings | Back-to-back bookings allowed; cancel is idempotent & frees room nights | Enforced & Tested |
| Calendar | `calendar` matrix distinguishes `booked`, `pending` (`open`), `available`, `paused`, check-in/out in 2 SQL queries | Enforced & Tested |
| Notifications | In-app `BookingNotification` + `BOOKING_NOTIFY_NUMBER` WhatsApp admin template alert | Enforced & Tested |
| WhatsApp | Duplicate & batched webhook `msg_id` handled safely via `ProcessedMessageId` + atomic `F("unread_message_count") + 1` | Enforced & Tested |
| WhatsApp | Invalid verify token returns `403`; `config` never exposes secret tokens/keys | Enforced & Tested |
| WhatsApp | `send_template_message` normalizes phone digits, rejects invalid phones (`400`), supports 0-param & multi-param templates | Enforced & Tested |
| WhatsApp | `total_unread_messages` returns total unread messages, contacts with unread, and unread booking notifications | Enforced & Tested |
| WhatsApp | `reset` & `DELETE .../messages/` wipe both PostgreSQL messages and Redis AI memory (`dawa_wa:data:<wp_number>`) | Enforced & Tested |
| WhatsApp AI | AI `create_booking` accepts either `check_out` OR `nights` | Enforced & Tested |
| ORM / Caching | Zero N+1 (`Booking.objects.with_related()` + `Prefetch(Room.objects.with_active_stats())`), composite B-tree indexes, and O(1) namespace-versioned Redis/LocMem cache invalidation | Enforced & Tested |
