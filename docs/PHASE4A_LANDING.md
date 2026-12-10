# Bayline Phase 4A

This page records the landing-page implementation and its original lab measurements. For the current advisor workspace and recorded walkthroughs, see the [cockpit implementation](PHASE4B_COCKPIT.md) and [project README](../README.md).

Bayline’s landing page is the public entry point for the Trackaroo AI Engineering Internship Round 2 service-desk submission. It opens the existing advisor workspace at `/app`. The baseline is `c6d76cb3633fffc819301be8b3fecc357b2ad665`. The supplied checkout was on `main`, with other work already present. [Official assignment](https://github.com/PratyushMishra-2nd/Trackaroo_Starter_Kit/blob/main/BRIEF.md)

## Design and behavior

| Section | Implementation |
| --- | --- |
| Navigation and hero | Sticky navigation with real anchors and cockpit links. The stationary black car, white studio lights, sweeping light and cyan reflections share a full-width scene with live editorial copy. The copy enters in sequence, followed by a restrained camera push and a Book, Care and Discover strip. |
| Trackaroo brands | Two identical tracks contain Tata, Bajaj, Chetak, KTM, Royal Enfield, Ather, Nissan and Ashok Leyland in that order. The measurement is one track width, the CSS translation is half the duplicated width, and the duration sets the speed to 46 px/s. |
| Conversation workflow | Three selectable message cards lead to an evidence-backed outcome via a traveling SVG signal. Automatic progression runs in view and holds the visitor’s choice after interaction. |
| Service floor | A workshop photograph with a cyan border on all four sides, scoped scroll parallax and a staggered list of service capabilities. |
| Multilingual | A stationary car, gold orbital tracks and selectable English, Hindi and Hinglish examples. The result identifies an understood Thursday request. |
| Human oversight | A single illustrative brake-concern review with an evidence sweep, sequential review stages and a displayed manager-review next step. |
| Cockpit showcase | A responsive white three-panel HTML preview with a gold frame, dealership sample content, the B-Monogram and exactly two cyan workshop arcs. |
| Closing and footer | Gold light waves, the final cockpit link, shared branding, internal links and Trackaroo project attribution. |

The approved video set the order and pacing. The latest hero and cockpit stills set their respective compositions, and the supplied logo and Trackaroo stills replaced the prototype’s obsolete marks. The workflow cards serve as the selection controls. The English, Hindi and Hinglish section reuses the black studio car and omits the unverified language labels from the older still. At narrow widths the hero text, artwork, editorial sections and product preview stack in a responsive reading order.

Native scrolling handles anchors and keyboard or touch input. CSS handles the finite reveals, transitions and persistent motion. Browser-supported view timelines provide transform-based parallax. An IntersectionObserver enables ambient motion on screen and separate observers start the illustrative timers. Effects disconnect observers and clear timers on route exit. The marquee’s Pause motion toggle stops automatic cycling and ambient animation across the page. Reduced motion provides a static marquee, disables parallax and traveling lights, and keeps all choices available. Keyboard focus, a skip link, semantic image alternatives, foreground evidence contrast and language tags are part of the implementation.

The landing examples use static data and perform zero workspace API calls. The case panel describes the manager next step as text. The React cockpit module loads when entering `/app`, which keeps its code and CSS out of the initial landing payload.

## Branding and assets

- `web/public/brand/` contains the standalone B-Monogram, dark- and light-background horizontal lockups, stacked tagline lockup and SVG favicon. The final PNG informed the vector geometry, including the detached upper cut and ice accent. The preview uses outlined Geist wordmarks and the shared navigation and footer render the wordmark as text next to the monogram.
- `studio-1440.webp`, `studio-2082.webp`, `studio-mobile.webp` and `orbit-car.webp` use clean artwork cut from the owner-supplied HTML prototype. The studio margins are feathered into the dark stage and the illustrative rear plate wording is obscured. The service-floor artwork and the two workshop margins for the cockpit backdrop come from the same supplied bundle. The cockpit arcs and all product UI are rendered separately. Original photography provenance beyond the supplied bundle was unavailable.
- The marquee uses the exact logo artwork served by Trackaroo under `/landing/brands/`. The originals were transparent PNGs, preserved locally as trimmed monochrome WebP files at uniform optical scale. The caption attributes the dealership relationship to Trackaroo as published on its site. The marks identify their respective brands for this submission, and no separate trademark license or endorsement appears in the supplied materials. [Trackaroo brand strip](https://www.trackaroo.in/)
- The existing Geist font stays in place. The local Bayline Devanagari WOFF2 is a subset of Noto Sans Devanagari 2.006 with the script range and shaping tables, distributed with its SIL OFL 1.1 notice. [Noto source](https://github.com/notofonts/devanagari)

## Verification

- `npm ci --cache /tmp/bayline-npm-cache --prefer-offline` installed from the existing lockfile. No frontend dependencies changed.
- `npm run typecheck`, `npm run lint`, `npm run build` and `git diff --check` passed.
- `PLAYWRIGHT_CHROMIUM_PATH="$HOME/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome" BAYLINE_WEB_URL=http://127.0.0.1:18745 npm run test:e2e` passed all nine tests. The initial Playwright executable was missing and the configured override selected the locally installed Chromium. The workspace checks ran against a temporary clean copy of the baseline API and mock tools, using rules-only mode and deterministic mock latency.
- Browser verification covered 1920×1080, 1440×900, 1366×768, 1280×720, 768×1024, 390×844 and 360×800. Playwright checked section presence, anchor offsets and history, scenario cycling, keyboard and language selection, motion controls, marquee ordering and wrapping, local image loads, layout bounds and the existing cockpit flow. The four desktop captures span approximately 6.7–7.0 viewport heights.
- Axe WCAG 2.0/2.1 A/AA reported 28 rule passes, one check for manual review and zero automated violations in the desktop run. Browser coverage used Chromium and emulated sizes. No field data or physical-device measurements were collected.

## Production lab measurements

The mobile Lighthouse 13.7 audit ran against the local Vite production preview with simulated throttling. These values describe that run.

| Metric | Measured result |
| --- | ---: |
| Performance / Accessibility / Best Practices / SEO | 87 / 100 / 100 / 92 |
| Largest Contentful Paint | 2.44 s |
| Cumulative Layout Shift | 0 |
| Total Blocking Time | 438 ms |
| Total page weight in the audit load window | 341,737 bytes |
| Image bytes transferred in the audit load window | 143,734 bytes |
| Initial Vite JavaScript | 320.10 kB raw / 101.38 kB gzip |
| Initial Vite CSS | 36.67 kB raw / 8.79 kB gzip |
| Deferred cockpit JavaScript | 38.61 kB raw / 12.81 kB gzip |

An unthrottled, unrecorded desktop Chromium run sampled 179 `requestAnimationFrame` intervals during native smooth scrolling. The median was 16.7 ms and p95 was 33.4 ms, with 15 samples above 25 ms and a maximum gap of 133.3 ms. The recording run measured 536 ms LCP, zero CLS, and four demo-click Event Timing durations of 72–88 ms. These are local lab timings. The click sample is separate from field INP.

## Local artifacts and handoff

All browser artifacts are local under `/tmp/bayline-phase4a/`. The `screens/` directory holds a `*-hero.png` and `*-full.png` for each of the seven sizes above, with individual section captures prefixed `1440x900-01` through `1440x900-09` and `390x844-01` through `390x844-09`. The audit files are `lighthouse-mobile.json`, `axe.json`, `screen-geometry.json`, `scroll-lab.json` and `walkthrough-lab.json`. The scrolling video is `recording/bayline-phase4a.mp4`.

The landing page presents its illustrative cockpit in `web/src/landing/CockpitShowcase.tsx`. The actual `/app` workspace is documented in the [Phase 4B implementation](PHASE4B_COCKPIT.md). The [README walkthrough](../README.md#see-it-in-action) records imports and actions in that workspace.

The exported Codex session is under `ai-logs/codex/01a25bc6-9ea0-7ae1-a86d-75f9a573ad47/`. The intended public text and archive were scanned with detect-secrets 1.5.0 and additional credential and private-path patterns. No credentials remained in the reviewed results.

## Scroll choreography refinement

The follow-up starts from `fd133a3`. Entrances now trigger when their content reaches the viewport. The workflow draws its active signal after the conversation cards arrive, the workshop gets a brief cyan light pass, and the language orbits trace in as the labels appear. The cockpit arcs lead into a perspective reveal with a gold frame highlight. The closing trails draw behind the call to action. The hero, workshop, and header progress line use native scroll timelines where available. The existing motion controls also govern the new effects.

On the same 1440×900 Chromium native-scroll probe, the committed baseline measured 16.7 ms median and 33.4 ms p95 across 175 frame intervals. Two runs of the refinement measured 16.7 ms median and 33.3 ms p95, with 189 and 192 sampled intervals. The initial gzip bundles measured 101.41 kB JavaScript and 9.78 kB CSS. The refinement added no dependencies or artwork payload.

TypeScript, ESLint, the production build, and all ten Playwright tests passed. The mobile Lighthouse lab run measured 91 performance, 100 accessibility, 2.39 s LCP, and zero CLS. The updated 48.96-second browser capture is `/tmp/bayline-motion/recording/bayline-motion.mp4`. The native scroll probe data and Lighthouse report are under `/tmp/bayline-motion/`.
