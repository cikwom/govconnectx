# Accessibility acceptance checklist

Automated checks are a starting point, not a WCAG conformance claim. Complete this checklist against a deployed test build and record the browser, assistive technology, viewport, tester and date. Do not mark a manual item complete without observed evidence.

## Automated coverage in the repository

- The frontend source check verifies image alternative text, auth form label wrappers, main landmarks, error alert regions, keyboard focus styling, skip navigation, reduced-motion/contrast/forced-colors CSS support and minimum target sizing.
- Playwright smoke tests exercise login keyboard focus order, keyboard form submission/error announcement, mobile navigation and a 640 CSS-pixel reflow viewport.
- The 640px viewport is only an automated approximation of the available CSS width at 200% zoom on a 1280px display. It is not a substitute for browser zoom testing.

## Manual keyboard-only acceptance

Test without a mouse:

- [ ] Start at the page top and use Tab/Shift+Tab to reach every interactive control in a logical order.
- [ ] Confirm focus is always visible and is not hidden behind sticky navigation, dialogs or overlays.
- [ ] Activate links and buttons with Enter; activate checkboxes and toggles with Space.
- [ ] Operate selects, menus, dialogs and tabs with expected arrow/Escape behavior.
- [ ] Confirm dialogs return focus to the control that opened them.
- [ ] Confirm skip navigation moves focus to the main content.
- [ ] Complete sign-in, registration, report submission, report comments, community posting and admin review without a pointer.

## Screen-reader acceptance

Test at minimum:
- Windows: NVDA with Firefox or Chrome.
- Apple: VoiceOver with Safari (desktop or iOS).

Verify:
- [ ] Page title, landmarks, headings and navigation are announced in a useful hierarchy.
- [ ] Form labels, required state, disabled state and validation errors are announced.
- [ ] Dynamic loading, success, error and unread-count updates are announced without excessive repetition.
- [ ] Report status, community post author/time and action names are understandable out of context.
- [ ] Icon-only controls have meaningful accessible names.
- [ ] Language changes update the document language and screen-reader pronunciation.

## Visual, zoom and motion acceptance

- [ ] Test 200% browser zoom at a 1280px desktop viewport.
- [ ] Test 400% zoom / 320 CSS-pixel reflow; content remains available without two-dimensional scrolling except for genuinely two-dimensional content.
- [ ] Check text contrast of at least 4.5:1 for normal text and 3:1 for large text; check essential controls and focus indicators against adjacent colors.
- [ ] Test Windows forced-colors/high-contrast mode.
- [ ] Enable reduced motion and confirm non-essential movement is removed or minimized.
- [ ] Test at 200% text scaling on a mobile device and confirm controls remain reachable.
- [ ] Confirm touch targets are comfortably usable and not crowded.

## Localization and plain-language review

Hausa, Igbo and Yoruba translations require review by fluent speakers familiar with Nigerian civic-service terminology. Do not treat machine-generated or string-complete translations as approved.

- [ ] Review report categories, location names, status labels and public-service terminology with native speakers.
- [ ] Verify date, number and name rendering in each supported language.
- [ ] Confirm untranslated strings fall back consistently and never expose raw translation keys.
- [ ] Review error messages and emergency-related wording for clarity and cultural appropriateness.

## Evidence record

For each test session record:
- build/commit SHA and deployment URL;
- browser, operating system, assistive technology and version;
- viewport and zoom level;
- scenarios completed and failures observed;
- screenshots/video or reproducible steps for each issue;
- tester and date.

Automated CI passing does not complete the manual checklist or establish formal WCAG conformance.
