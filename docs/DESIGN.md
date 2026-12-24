# Design System & UX Specification

## Brand Identity

- **Product Name**: Sieve
- **Tagline**: *Think freely. Share safely.*
- **Design Direction**: **Playful protection** — inspired by digital guardians, inspection checkpoints, and retro-futuristic scientific instruments.
- **Tone**: Lively, minimal, modern, and professional.
- **Anti-Patterns (Avoid)**: High-density "wall of telemetry" dashboards, generic purple AI gradients, dark terminal/hacker aesthetics, and decorative charts without clear operational decisions.

## Color Palette & Accessible Contrast

| Token | Hex | Role |
| :--- | :--- | :--- |
| `electric-lime` | `#C8F54A` | Primary accent, guardian eyes, active checkpoint highlight, allow/pass indicator |
| `dark-ink` | `#242B24` | Primary text, borders, high-contrast headings, dark instrument panels |
| `safety-orange` | `#FF794A` | Block/high-severity alert, credential/injection warning badge |
| `chalk` | `#F6F7ED` | Primary application canvas background |
| `ice-blue` | `#B9D9FF` | Secondary informational highlight, redacted/sanitized state accent |
| `white` | `#FFFFFF` | Elevated cards, form surfaces, drawer backgrounds |

### Contrast Rules
- Always pair `dark-ink` (`#242B24`) text on `chalk`, `white`, `electric-lime`, and `ice-blue` surfaces to maintain WCAG AA contrast (≥ 4.5:1 for body text).
- Never place white or light gray text on `electric-lime` (`#C8F54A`).
- Reserve `safety-orange` (`#FF794A`) for meaningful risk/block states with dark ink text or explicit accessible badges.

## Typography

- **Headings**: `Space Grotesk` (geometric, retro-futuristic precision; weights 500–700).
- **Interface & Body**: `DM Sans` (clean legibility for tables, controls, and descriptions; weights 400–600).
- **Monospace**: System monospace (`ui-monospace`) strictly for API key prefixes, policy/pattern identifiers, and structured metadata codes.

## Mascot

- **Character**: A compact, friendly robotic guardian with `electric-lime` (`#C8F54A`) eyes and a clean retro-futuristic silhouette (rounded instrument chassis, subtle visor/lens motif).
- **Usage**: Appears in the Overview welcome banner and empty states (e.g., no events yet). Keep vector/SVG lightweight and calm; avoid distracting idle animations.

## Information Architecture (4 Main Pages)

1. **Overview (`/`)**
   - **Welcome Banner**: One illustrated banner featuring the Sieve guardian mascot and workspace status.
   - **Three Essential Metrics**: Total Inspected Requests, Redacted/Blocked Interventions, and Average Checkpoint Latency (avoid extra vanity charts; at most one restrained Recharts trend spark/bar if operationally useful).
   - **Security Checkpoint Visualization**: Interactive summary of the 5-stage inspection pipeline.
   - **Recent Security Events**: Compact table of the latest 5–10 sanitized events linking into Requests.
2. **Requests (`/requests`)**
   - Filterable list by decision (`ALLOW`, `REDACT`, `BLOCK`), source (`gateway`, `playground`), and time window.
   - Progressive disclosure drawer/panel showing stage timings, evaluated policy IDs, and finding metadata (categories, severities, counts, confidence)—no stored raw or preview prompt/response text.
3. **Policies (`/policies`)**
   - Clear rule cards for multiple enabled policies with priority ordering, PII handling (`allow`/`redact`/`block`), credential detection (`block`/`redact`), prompt injection threshold slider, and response inspection toggle.
4. **Playground (`/playground`)**
   - Split-panel instrument view: prompt composer (with synthetic quick-test presets) on one side, live **Signature Checkpoint** trace and ephemeral in-session sanitized output on the other (only metadata is persisted).

## Signature Interaction: The Security Checkpoint

Every inspected request steps visibly through five sequential instrument stages:
1. **Request Inspection** — Auth, workspace resolution, schema/size validation.
2. **Privacy Detection** — Presidio/spaCy PII entity scan.
3. **Threat Screening** — Regex credential scan + local prompt injection classifier score.
4. **Policy Evaluation** — Deterministic precedence evaluation (`BLOCK` > `REDACT` > `ALLOW`).
5. **Forwarding Decision** — Forward (clean or redacted) to provider + response inspection, or return structured block response.

Use subtle motion (200–300ms stage transitions, `prefers-reduced-motion` respected), explicit status labels (`ALLOW`, `REDACT`, `BLOCK`), generous whitespace, and progressive disclosure for finding details.
