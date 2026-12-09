---
version: alpha
name: "BudgetPilot"
description: "BudgetPilot dashboard: fresh green, soft and friendly. Generated with Tailkits DESIGN.md Studio."
colors:
  background: "#FCFDFA"
  foreground: "#111909"
  card: "#FEFFFD"
  card-foreground: "#2F3529"
  popover: "#FEFFFD"
  popover-foreground: "#2F3529"
  primary: "#2E7D32"
  primary-foreground: "#F6FCF6"
  secondary: "#EFF5EA"
  secondary-foreground: "#2F3529"
  muted: "#F2F7ED"
  muted-foreground: "#5F6658"
  accent: "#E2F5E1"
  accent-foreground: "#093E0E"
  destructive: "#B8191D"
  border: "#DFE5DA"
  input: "#DFE5DA"
  ring: "#2E7D32"
  chart-1: "#53A155"
  chart-2: "#C88A2A"
  chart-3: "#00C3D3"
  chart-4: "#469544"
  chart-5: "#CA7C45"
typography:
  headline-display:
    fontFamily: "Geist"
    fontSize: 39.8px
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: -0.025em
  headline-lg:
    fontFamily: "Geist"
    fontSize: 33.2px
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: -0.02em
  headline-md:
    fontFamily: "Geist"
    fontSize: 23px
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: -0.01em
  body-lg:
    fontFamily: "Geist"
    fontSize: 17.5px
    fontWeight: 400
    lineHeight: 1.6
  body-md:
    fontFamily: "Geist"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.6
  body-sm:
    fontFamily: "Geist"
    fontSize: 14.6px
    fontWeight: 400
    lineHeight: 1.5
  label-md:
    fontFamily: "Geist"
    fontSize: 14.6px
    fontWeight: 500
    lineHeight: 1.2
rounded:
  sm: 4px
  md: 5px
  lg: 6px
  xl: 10px
  full: 9999px
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 32px
  xl: 64px
  gutter: 24px
components:
  page:
    backgroundColor: "{colors.background}"
    textColor: "{colors.foreground}"
    typography: "{typography.body-md}"
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    typography: "{typography.label-md}"
    rounded: "{rounded.lg}"
    padding: 10px
  button-secondary:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.secondary-foreground}"
    typography: "{typography.label-md}"
    rounded: "{rounded.lg}"
    padding: 10px
  button-destructive:
    backgroundColor: "{colors.destructive}"
    textColor: "{colors.primary-foreground}"
    rounded: "{rounded.lg}"
    padding: 10px
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.card-foreground}"
    rounded: "{rounded.xl}"
    padding: 24px
  popover:
    backgroundColor: "{colors.popover}"
    textColor: "{colors.popover-foreground}"
    rounded: "{rounded.lg}"
    padding: 8px
  muted-panel:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.muted-foreground}"
    rounded: "{rounded.xl}"
    padding: 24px
  badge-accent:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-foreground}"
    typography: "{typography.label-md}"
    rounded: "{rounded.full}"
  divider:
    backgroundColor: "{colors.border}"
    height: 1px
  input-outline:
    backgroundColor: "{colors.input}"
    height: 1px
  focus-ring:
    backgroundColor: "{colors.ring}"
    width: 2px
  chart-series-1:
    backgroundColor: "{colors.chart-1}"
    size: 12px
  chart-series-2:
    backgroundColor: "{colors.chart-2}"
    size: 12px
  chart-series-3:
    backgroundColor: "{colors.chart-3}"
    size: 12px
  chart-series-4:
    backgroundColor: "{colors.chart-4}"
    size: 12px
  chart-series-5:
    backgroundColor: "{colors.chart-5}"
    size: 12px
---

# Local Monitor

## Overview

Local Monitor is optimistic and approachable: a leafy green primary, sunny accents in charts and big soft corners. Good for consumer apps, wellness, education and community products.

## Colors

Token names follow shadcn/ui, so the same values work as a shadcn theme and as Tailkits UI tokens.

- **Background (#FCFDFA):** page ground.
- **Foreground (#111909):** headlines and strong text.
- **Primary (#2E7D32):** primary actions, links and highlights.
- **Primary Foreground (#F6FCF6):** text and icons on primary.
- **Secondary (#EFF5EA):** secondary buttons and quiet fills.
- **Muted (#F2F7ED):** muted panels and alternating bands.
- **Muted Foreground (#5F6658):** captions, descriptions and secondary text.
- **Accent (#E2F5E1):** active and hovered items.
- **Border (#DFE5DA):** hairlines, dividers and card outlines.
- **Destructive (#D01D21):** errors and destructive actions.
- **Chart 1 to 5:** data series and the pastel tints behind hero and feature sections.

## Typography

- **Headlines:** System Sans, bold, tight tracking. Display 39.8px, large 33.2px, medium 23px.
- **Body:** System Sans at 16px with 1.6 line height; 17.5px for lead paragraphs, 14.6px for small print.
- **Scale:** each step is 1.2x the previous one.

## Layout

A 4px base grid. Sections use 64px vertical rhythm on desktop and 32px on mobile; content sits in a 1280px container with 24px gutters.

## Elevation & Depth

Depth comes from hairline borders and very soft shadows (2px offset, 10px blur, 5% black). Avoid stacking shadows.

## Shapes

Controls use a 6px radius (`lg`); cards and panels scale up from it (10px). Pills and avatars are fully rounded.

## Components

- **Buttons:** primary for the single main action per view, secondary for everything else.
- **Cards:** card background with a border hairline; 24px padding.
- **Inputs:** background fill, input outline, focus ring in the ring colour.

## Motion

- **Feel:** Calm. Slow, soft fades with no overshoot. Editorial and quiet.
- **Durations:** fast 200ms (hover, press), base 340ms (toggles, menus), slow 560ms (entrances, large panels).
- **Easing:** standard `cubic-bezier(0.25, 0.1, 0.25, 1)`, emphasized `cubic-bezier(0.16, 1, 0.3, 1)` for entrances, exit `cubic-bezier(0.4, 0, 1, 1)`.
- **Springs:** gentle stiffness 90 / damping 19 over 900ms (0% overshoot); snappy stiffness 220 / damping 30 over 520ms (0% overshoot).
- **Entrance distance:** 12px.
- **Reduced motion:** honour `prefers-reduced-motion: reduce`; every duration collapses to 0.01ms.

## Do's and Don'ts

- Do use rounded, generous cards
- Do keep illustrations and accents warm
- Don't use green for error or warning states
- Don't let bounce motion run on every element