# Yasa cat

Telegram Mini App for booking a manicure with Yaroslava in Moscow, Novogireevo.
Clients select a service and optional additions, see real availability, enter their
name and Telegram contact, create a booking, then attach a deposit receipt. The
master reviews receipts and manages bookings, prices, schedule, settings and work
photos. Existing Telegram access checks determine who may open the master cabinet.

Preserve the existing Supabase database, all services and prices, deposits,
receipt storage, booking statuses, cancellation and rescheduling actions,
work photos and reminders at 24 and 2 hours. Payment requisites stay removed.
Do not send real bookings, receipts or notifications as part of UI testing.

The deployment target is the user's existing Oblako VPS. The previous deployment
used the `/b/yasakat` prefix on Enzonic. Keep the app independent of other bots.

## UI task, December 2026

Refresh the client flow and master cabinet for use in Telegram on a phone.
Use the existing factual copy and photography. Prioritize readable prices,
clear selection states, comfortable touch targets and safe-area spacing.
