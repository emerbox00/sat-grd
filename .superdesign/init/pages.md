# Pages

## / (Demo — Resumen general)
Entry: frontend/src/pages/Dashboard.tsx
Dependencies:
- frontend/src/components/Layout.tsx
  - frontend/src/components/ui.tsx
- frontend/src/components/MapView.tsx
- frontend/src/components/ui.tsx
- frontend/src/styles.css

## /captura (Captura en campo, mobile PWA, no shell)
Entry: frontend/src/pages/Capture.tsx
Dependencies:
- frontend/src/styles.css (classes .cap*, .gps, .net, .btn.big)

## /verificador.html (public verifier, standalone)
Entry: frontend/verificador/verificador.html
Dependencies:
- frontend/verificador/main.ts
- frontend/verificador/style.css

## /areas/:id
Entry: frontend/src/pages/AreaDetail.tsx
Dependencies: Layout.tsx, MapView.tsx, Charts.tsx, Environment.tsx, ImageCompare.tsx, ui.tsx

## /login
Entry: frontend/src/pages/Login.tsx
