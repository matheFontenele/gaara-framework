# Accessibility

> WCAG AA is the floor, not a feature. Walk the list below before calling a screen done; an unverified criterion is an open item, not a pass.

---

## 1. Contrast

- Body text ≥ 4.5:1 against its background; large text (≥ 24 px, or ≥ 19 px bold) ≥ 3:1.
- UI components and their states — borders, icons, focus rings — ≥ 3:1.
- Never carry meaning in color alone: pair a red error border with an icon or the word "required".
- Check the real background, including images and gradients, not just the base surface.

---

## 2. Visible focus and keyboard

- Every interactive element shows a visible focus ring; removing the outline without a replacement is a defect.
- Tab order follows the visual order; no keyboard trap.
- Everything reachable by mouse is reachable by Enter/Space; menus and dialogs close on Esc.
- A skip-to-content link for repeated nav; landmarks (`<nav>`, `<main>`, `<aside>`) for screen-reader navigation.

---

## 3. Labels and names

- Every input has a visible, associated `<label>` — a placeholder is not a label.
- The accessible name stands without context: a "Remove" button in a list reads "Remove <item>".
- Errors are announced and tied to the field (`aria-describedby`), not only drawn beside it.
- Required and format hints are text, not an asterisk with a footnote.

---

## 4. Images and media

- Decorative image → empty `alt=""`; meaningful image → `alt` states what it conveys, not "image of".
- Charts and icon-only buttons need a text alternative (visually hidden or `aria-label`).
- Video with speech needs captions; audio needs a transcript.

---

## 5. Touch target and motion

- Target ≥ 24×24 px (the WCAG 2.2 minimum); prefer 44×44 for touch.
- Space targets apart so a tap cannot hit the neighbour.
- Respect `prefers-reduced-motion`: cut non-essential animation and never auto-play movement that cannot be paused.

---

## 6. Semantic markup before ARIA

Prefer the native element: `<button>`, `<a>`, `<nav>`, `<dialog>`. A styled `<div>` must earn `role`, `tabindex` and key handlers — and usually should just be the native element. ARIA changes the name, not the behavior: `role="button"` hands a screen reader a button that a keyboard cannot press.

---

## 7. The review line

Report as a checklist, each item pass or fail with evidence: the contrast ratio measured, the focus ring seen, the tab order walked, the label inspected (`Input.tsx:12`). A claim of AA with no check behind it is a guess.
