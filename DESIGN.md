# Yasa cat booking interface

The interface is for choosing and managing a real visit on a phone. Light surfaces
support daylight use and reading prices; wine controls distinguish the main
action from optional actions. Client and master screens share the same system.

## Tokens

Background `#fcf9f7`, paper `#fff`, text `#382b30`, secondary text `#75656b`,
border `#e8dfe1`, blush `#f0dfe4`, accent `#743c51`, soft panel `#f4ebee`.
Onest, self-hosted regular and semibold, with native platform fallbacks.
Headings 21–40px, body 15px, labels 13px, fields at least 16px.
Spacing 4, 8, 12, 16, 20, 24 and 32px; corner radii 12, 16, 20 and 24px.

## Components and behavior

Primary actions use solid wine, white text and a 54px target. Secondary actions
use a blush surface. Selected services have a full wine border and radio mark;
selected dates and times use solid wine. Additions expose checkbox semantics.
Cards contain the actual service, booking or photo, with no invented statistics.
Keep the main navigation fixed with space for both content and device safe areas.

Press feedback scales a control to 0.98 over 140ms. Hover effects only apply to a
mouse or trackpad. Reduced motion removes transforms. No scroll animation, loops,
heavy effects or extra animation libraries. Zoom and content selection remain
available. Show visible focus rings for keyboard users.

Keep the current booking, receipt, calendar, access and reminder implementation.
Never use UI screenshots or preview data to create real client bookings.
