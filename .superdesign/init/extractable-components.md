# Extractable components

## AppShell (TopBar + Sidebar)
- Source: `frontend/src/components/Layout.tsx`
- Category: layout
- Description: dark top bar with brand SAT-GRD, search, date range, sources status, notifications, profile; left sidebar nav with alert counts
- Extractable props: activeItem (string, default "resumen"), alertCount (number, default 8)
- Hardcoded: nav labels and unicode icons, brand text, CSS

## Card
- Source: `frontend/src/components/ui.tsx`
- Category: basic
- Description: panel with uppercase small title header and body
