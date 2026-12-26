# Ease Health UI Design Standard

This project follows the shared product-design standard while preserving the existing Ease Health identity and accessibility patterns.

## Principles
- Prefer clear information hierarchy over decoration. Every screen should make the primary task obvious.
- Use the existing CSS variables, typography and component patterns in `static/style.css`; do not introduce a second visual identity or arbitrary brand colors.
- Use a consistent 4 px spacing rhythm. Prefer a small, documented spacing scale over one-off values.
- Keep geometry crisp: square or minimally rounded controls, restrained borders, and no decorative shadows unless an existing component already uses them for a functional reason.
- Use typography, alignment and whitespace to distinguish headings, labels, values, helper text and warnings.
- Keep forms compact, clearly labelled and keyboard accessible. Associate errors with their inputs and preserve entered values after validation failures.
- Use semantic HTML, visible focus states, sufficient contrast and responsive layouts. Do not communicate status by color alone.

## Implementation rules
- Extend existing templates and CSS before introducing new frameworks, component libraries or build tooling.
- Keep JavaScript progressive-enhancement friendly; validate again on the server.
- Escape untrusted content. Never inject model output as raw HTML.
- Distinguish AI suggestions from verified records. Medical OCR candidates must be labelled unverified and must never silently populate a prescription.
- New pages and components must work at mobile widths and with keyboard navigation.
- Keep design tokens and shared components centralized; avoid duplicated inline styling.

## Review checklist
- Does the UI follow existing Ease Health colors and typography?
- Is spacing consistent with the 4 px rhythm?
- Are borders and radii restrained and consistent?
- Are labels, validation, focus and contrast accessible?
- Is user/model content escaped and uncertainty visible?
- Does the component work on mobile without horizontal overflow?
