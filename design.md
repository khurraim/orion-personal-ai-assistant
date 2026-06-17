---
name: ORION Tactical Interface
colors:
  surface: '#131314'
  surface-dim: '#131314'
  surface-bright: '#3a393a'
  surface-container-lowest: '#0e0e0f'
  surface-container-low: '#1c1b1c'
  surface-container: '#201f20'
  surface-container-high: '#2a2a2b'
  surface-container-highest: '#353436'
  on-surface: '#e5e2e3'
  on-surface-variant: '#b9cacb'
  inverse-surface: '#e5e2e3'
  inverse-on-surface: '#313031'
  outline: '#849495'
  outline-variant: '#3a494b'
  surface-tint: '#00dbe7'
  primary: '#e1fdff'
  on-primary: '#00363a'
  primary-container: '#00f2ff'
  on-primary-container: '#006a71'
  inverse-primary: '#00696f'
  secondary: '#b3c5ff'
  on-secondary: '#002b75'
  secondary-container: '#0266ff'
  on-secondary-container: '#f9f7ff'
  tertiary: '#fff6ed'
  on-tertiary: '#412d00'
  tertiary-container: '#ffd58c'
  on-tertiary-container: '#7e5900'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#74f5ff'
  primary-fixed-dim: '#00dbe7'
  on-primary-fixed: '#002022'
  on-primary-fixed-variant: '#004f54'
  secondary-fixed: '#dae1ff'
  secondary-fixed-dim: '#b3c5ff'
  on-secondary-fixed: '#001849'
  on-secondary-fixed-variant: '#003fa4'
  tertiary-fixed: '#ffdea8'
  tertiary-fixed-dim: '#ffba20'
  on-tertiary-fixed: '#271900'
  on-tertiary-fixed-variant: '#5e4200'
  background: '#131314'
  on-background: '#e5e2e3'
  surface-variant: '#353436'
typography:
  display-lg:
    fontFamily: Sora
    fontSize: 48px
    fontWeight: '800'
    lineHeight: '1.1'
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Sora
    fontSize: 32px
    fontWeight: '600'
    lineHeight: '1.2'
    letterSpacing: 0.05em
  headline-sm:
    fontFamily: Sora
    fontSize: 20px
    fontWeight: '600'
    lineHeight: '1.2'
  body-lg:
    fontFamily: JetBrains Mono
    fontSize: 16px
    fontWeight: '400'
    lineHeight: '1.6'
  body-md:
    fontFamily: JetBrains Mono
    fontSize: 14px
    fontWeight: '400'
    lineHeight: '1.5'
  label-caps:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '700'
    lineHeight: '1'
    letterSpacing: 0.1em
  code-snippet:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: '400'
    lineHeight: '1.4'
spacing:
  unit: 4px
  gutter: 16px
  margin-mobile: 16px
  margin-desktop: 32px
  panel-padding: 24px
---

## Brand & Style
The design system is engineered for the Operational Responsive Intelligence & Optimization Network. It embodies a **Cyberpunk Minimalist** aesthetic fused with **Military-Grade HUD** functionalism. The UI is designed to feel like a high-bandwidth bridge between human operators and advanced AI.

The atmosphere is "Dark-Mode First," utilizing high-contrast accents against obsidian depths to reduce eye strain during long-duration monitoring. The emotional response is one of **absolute precision, authority, and technological superiority**. Visuals should feel "active"—as if the system is constantly processing and scanning in the background. Key stylistic drivers include micro-detailing, technical data density, and ethereal glows that simulate light-emitting hardware.

## Colors
The palette is rooted in the void of deep space, using `#0A0A0B` as the foundational darkness.

- **Cyan Pulse (#00F2FF):** The primary interactive color. Used for active states, data highlights, and "power-on" signatures.
- **Logic Blue (#0066FF):** The secondary color for systemic information, non-critical telemetry, and depth layering.
- **Alert Amber (#FFB800):** Reserved strictly for warnings, system overrides, and high-priority notifications.
- **Surfaces:** Utilize varying shades of obsidian and charcoal to differentiate panels. Backgrounds should occasionally feature a subtle scan-line pattern (1px horizontal lines at 3% opacity).

## Typography
This design system utilizes a dual-font strategy to balance editorial impact with technical utility.

- **Headlines (Sora):** A geometric sans-serif with a wide stance. It provides the futuristic, structural weight required for section headers and titles.
- **Data & Body (JetBrains Mono):** A high-legibility monospaced font used for all telemetry, labels, and system readouts. It reinforces the "military-grade code" aesthetic.

**Formatting Rules:**
- Use uppercase for all labels and small headers to mimic hardware markings.
- Apply a subtle `text-shadow` (0 0 8px) to primary-colored text to simulate a CRT/HUD glow.

## Layout & Spacing
The layout follows a **Rigid Grid** philosophy, mirroring a cockpit multi-function display (MFD).

- **Grid:** A 12-column fluid system with 16px gutters. Elements should align strictly to a 4px baseline grid to maintain technical "sharpness."
- **Panels:** Content is organized into modular "blades" or "sectors." Each sector should have a 1px border.
- **Responsive Behavior:** On desktop, panels can be multi-column. On mobile, panels stack vertically, and decorative HUD elements (like corner brackets) are simplified or removed to preserve screen real estate.

## Elevation & Depth
Depth is achieved through **Glassmorphism** and **Luminous Layering** rather than traditional shadows.

- **Tiers:** Surfaces at higher "altitudes" (closer to the user) use a lighter background blur (20px) and a higher opacity stroke.
- **Backdrop:** Use a `backdrop-filter: blur(12px) brightness(0.8)` for modal overlays and floating panels.
- **Glows:** Instead of drop shadows, use `box-shadow: 0 0 15px rgba(0, 242, 255, 0.15)` to suggest that the UI elements are projecting light onto the surface below.

## Shapes
The shape language is **aggressive and architectural**.

- **Corners:** Strictly 0px (Sharp). Use 45-degree "clipped corners" for buttons and primary containers to evoke a stealth-aircraft or military-hardware aesthetic.
- **Brackets:** Use L-shaped corner brackets (1px width) to frame important data sets or active focus areas.

## Components

- **Buttons:** Sharp-edged or clipped-corner containers. Primary buttons have a solid Cyan Pulse background with black text. Secondary buttons are "ghost" style with a 1px cyan border and a subtle hover glow.
- **Data Chips:** Small, monospaced labels encased in a 1px border. Use a "blinking" cursor animation for active status chips.
- **Input Fields:** Bottom-border only or full micro-border. On focus, the border should "travel" (animate) around the perimeter.
- **Progress Bars:** Segmented blocks rather than a solid line. A "scanning" light effect should pass through the filled portion of the bar.
- **Cards/Panels:** Must feature a "Header Bar" with a small technical ID (e.g., `SEC_04 // ORION_NET`) in the top left corner.
- **Crosshairs:** Interactive elements (like image viewers or maps) should feature animated crosshair overlays that follow the cursor.
