# Dawa Village Dashboard

Admin dashboard for **Dawa Village** (Kampala, Uganda). This repository contains only the frontend; it uses the hosted API at https://api.dawavillage.com.

- **Live dashboard:** https://panel.dawavillage.com
- **API docs:** https://api.dawavillage.com/api/docs/

## Built With
React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query and React Router v7.

## Pages
- **Dashboard:** key numbers and room availability by date
- **Rooms:** details, photos, and open or paused status
- **Bookings:** create, edit, cancel and delete bookings
- **Calendar:** room-by-date occupancy
- **Notifications:** booking alerts
- **Reports:** filters and export
- **Chats:** WhatsApp messages, emojis, file sharing, templates and the auto-bot switch
- **Templates:** WhatsApp message templates
- **Hotel info**, **Admins** and **Account**

## Run Locally
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. This uses the live API, so changes and WhatsApp messages are real.

To use another API, create `frontend/.env.local`:
```bash
API_PROXY_TARGET=http://127.0.0.1:8000
```

## Build
```bash
cd frontend
npm run build
```
The finished site is written to `frontend/dist`.

## Deploy
Create `deploy.env` in the repo root with the server address:
```bash
HOST=<server ip>
```
Then run:
```bash
./deploy.sh
```
It builds the dashboard and serves it on port 4000. The server needs Docker or nginx.

Optional settings in `deploy.env`: `SSH_USER` (default `root`), `PORT` (default `4000`) and `API_HOST` (default `api.dawavillage.com`). Do not put passwords in this file.

## Project Structure
```
frontend/src/api          API client and data types
frontend/src/components   Shared components
frontend/src/pages        One file per page
frontend/public           Static images
deploy.sh                 Builds and deploys the dashboard
```
