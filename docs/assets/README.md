# README artwork

The banner and workflow illustration were generated with the built-in **imagegen** tool. They are conceptual documentation artwork, not measured results or proof artifacts. The banner is the README's main visual; the detailed workflow remains available as a linked diagram.

The visual direction follows the [SuperMimic project website](https://supermimic.github.io/): prominent typography, generous whitespace, concise highlights, and direct entry points. The wording and artwork were created for PLC-MAS.

## Banner prompt

```text
Use case: infographic-diagram
Asset type: a premium research-software GitHub README banner for PLC-MAS.
Primary request: a striking, concise typographic cover with a small technically accurate workflow illustration. Very wide 3:1 landscape, approximately 2400 by 800. Warm white / almost white background, deep midnight navy typography, restrained teal and violet accents. Clean editorial design with generous whitespace; no panels filling the whole page, no UI widgets, no photographic mockup.
Typography is the hero: the exact text "PLC-MAS" in an exceptionally large, heavy, beautiful geometric sans-serif across the upper left and center. Make it visually dominant, approximately 250 pixels tall in a 2400-pixel-wide canvas, so it remains bold and readable on GitHub. Beneath it a much smaller single line exactly "Agent-guided PLC programming".
On the far right of the title, a beautiful compact isometric industrial PLC rack drawn with precise fine navy outlines, white surfaces, small teal status lights, with two subtly hovering source-code sheets. This is an illustration, not a product photo. No brands, humanoids, brains, or logos.
In the bottom third, one minimal horizontal conceptual flow, small relative to the huge wordmark but clearly legible: "Requirements" arrow to "Generate & compile" arrow to "Retained candidate". From the retained candidate, split one clean line into TWO separate endpoint labels stacked vertically at the far right: "Functional tests" and "Formal evidence". Thin precise arrows, a tiny document icon beside Requirements and a tiny code icon beside Generate & compile; no other labels. Formal evidence and functional tests must be parallel branches from the retained candidate, never serial.
Include only these verbatim labels and title. No statistics, badges, percentage claims, green checks, extra slogans, watermarks, website address, page border, or headings. Avoid gradients and shadows. The result should feel as polished as a leading robotics research project's identity, but specific to industrial PLC code research. Deliver one finished image.
```

## Workflow prompt

```text
Use case: infographic-diagram
Asset type: high-resolution landscape architecture illustration for the GitHub README of PLC-MAS, a research code release about agent-guided PLC code generation, cross-platform testing, and source-level verification.
Primary request: create a beautiful, technically faithful scientific workflow diagram, editorial engineering illustration, wide 2:1 canvas around 2048 by 1024. A restrained warm-white background, thin navy technical line work, teal generation path, muted terracotta clarification accent, muted violet formal-evidence accent. Crisp flat vector-like raster illustration, ample whitespace, large highly legible sans-serif lettering, precise arrows, tasteful small isometric PLC hardware and document icons. No corporate logos.
Composition: at the top left a compact title exactly "From requirements to evidence". Across the upper half, four spacious numbered nodes connected only left to right:
01 "Public requirements" with small document icon.
02 "Plan & clarify" with small dialogue icon and sublabel "Intent / Formal".
03 "Generate & compile" with code and small PLC rack illustration and sublabel "Up to 2 repairs". A short feedback loop returns compiler diagnostics to this same generation node only.
04 "Retain candidate" with document and fingerprint-style icon.
In the lower half, the retained candidate branches into TWO clearly distinct evidence paths, not a serial pipeline. Left lower panel title "Functional testing", subtitle "CODESYS / TIA Portal", with small waveform icon. A separate small input labeled "Private acceptance cases" connects ONLY to this panel. Right lower panel title "Formal verification", subtitle "CODESYS route", containing two parallel compact blocks labeled "PLCverif + source review" and "PLCModelChecker". A separate small input labeled "Fixed contract" connects ONLY to this formal panel.
Bottom-right small caption exactly "Separate evidence. Explicit scope."
Constraints: include every quoted label verbatim and use no other text. Keep all text large enough for a 900px-wide README. No metrics, pass badges, percentage claims, test success checkmarks, robots, brains, invented results, UI screenshots, watermarks, or additional steps. No feedback from either evidence path to generation. The illustration is conceptual documentation, not measured results. All arrows must have clear destinations and must not cross labels. Both lower evidence panels must be fed by the retained candidate. Deliver one finished image.
```
