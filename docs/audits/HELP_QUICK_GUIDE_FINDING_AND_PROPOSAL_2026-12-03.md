# Quick Guide Blank-Dialog Bug Finding & External Editable Help Proposal

**Date:** 2026-12-03  
**Prepared by:** Gemini 4 Neon (AI Orchestra Executor)  
**For:** Project Lead (GPT-6) adjudication  
**Reviewed baseline:** `main` at `b6fe5f4340bb5557fd1a1c745e31fe543807be31` (application `1.0.46`)  
**Reported from runtime:** User Windows GUI screenshot on `v1.0.42` (`src/gui.py::_show_help()` is unchanged between `v1.0.42` and current `main` `v1.0.46`)  
**Document type:** Findings report and improvement proposal only — no application source, tests, or version metadata are modified in this Draft PR.

---

## 1. Executive Summary

1. **Confirmed P1 GUI Defect (`H-01`):** Opening **Help → Quick Guide** (or pressing `F1`) renders an almost empty white dialog displaying only the header (`Quick Guide` + subtitle) and the first section title (`I want Story / Dialogue data`), with no body text, no remaining sections, no `Close` button, and an inactive scrollbar.
   - **Root cause verified in `src/gui.py` (`KyoukaAssetExplorerApp._show_help()`):** `body_label = tk.Label(..., pady=(0, 8))` passes a 2-tuple `(0, 8)` to classic `tk.Label`'s `-pady` option. Unlike `pack(pady=(0, 8))` or `ttk` `padding`, classic `tk.Label` only accepts a scalar screen distance for `pady`, causing Tcl/Tk to raise `_tkinter.TclError: bad screen distance "0 8"` on the first section and abort dialog construction mid-build.
2. **User Feature Proposal (`P-HELP-01`):** The project owner (`ImaterialC`) proposed moving Help / Quick Guide content out of hardcoded Python tuples in `src/gui.py` into an **external editable file** so guides can be expanded, maintained, customized, or translated without editing application source code.

---

## 2. Verified Finding — `H-01` (P1 UI Defect): Quick Guide Crashes Mid-Construction

### Affected Code
- `src/gui.py` → `KyoukaAssetExplorerApp._show_help()` (unchanged since PR #39; last `src/gui.py` commit on `main` is `0d93e329e938d35a50e5eaebb79d7490e055edb3`, which touched only image-format validation).

### Source Evidence

Inside `KyoukaAssetExplorerApp._show_help()`, the dialog loops through 7 hardcoded `(heading, description)` pairs:

```python
for heading, description in sections:
    title_label = tk.Label(
        inner,
        text=heading,
        ...,
        padx=0,
        pady=5,          # Scalar int -> succeeds; renders "I want Story / Dialogue data"
    )
    title_label.pack(fill="x", anchor="w")
    body_label = tk.Label(
        inner,
        text=description,
        ...,
        padx=0,
        pady=(0, 8),     # BUG: 2-tuple invalid for tk.Label -pady -> TclError: bad screen distance "0 8"
    )
    body_label.pack(fill="x", anchor="w")
    descriptions.append(body_label)
```

### Exact Failure Mechanism (Matches User Screenshot 1:1)
1. `win` (`tk.Toplevel`), `outer`, `header` (`Quick Guide` + subtitle), `content_frame`, `canvas`, `scrollbar`, and `inner` are created and gridded normally.
2. On iteration 1 (`"I want Story / Dialogue data"`), `title_label` uses scalar `pady=5`, succeeds, and packs the first heading onto the screen.
3. Immediately after, `body_label = tk.Label(..., pady=(0, 8))` raises `_tkinter.TclError: bad screen distance "0 8"`.
4. Tkinter catches/logs the callback exception without crashing the main loop, leaving the half-constructed `Toplevel` window visible:
   - Zero body text rendered.
   - Sections 2–7 never created.
   - `_resize_content`, `_update_scroll_region`, and `<MouseWheel>` bindings never attached (scrollbar stays unconfigured).
   - Footer `Close` button, `<Escape>` binding, and dialog centering never executed.

### Secondary UX Defect Observed in the Same Method
- `canvas.bind("<MouseWheel>", _on_mousewheel)` binds wheel scrolling only to the `tk.Canvas` widget, not to `inner` or child labels. On Windows, hovering over child `tk.Label` widgets prevents mouse-wheel scrolling of the guide.

### Existing Test Coverage Gap
- `tests/test_gui_settings_and_presets.py` covers Help-menu command tooltips (`test_help_menu_commands_have_beginner_tooltips`), but does not instantiate or invoke `_show_help()` and therefore did not catch the invalid `tk.Label` `pady=(0, 8)` option in CI.

---

## 3. User Idea & Engineering Proposal — External Editable Help / Quick Guide

### Problem Statement & User Intent
- Even after fixing `H-01`, the 7 hardcoded `(heading, description)` tuples inside `src/gui.py` are terse and coupled to Python source code.
- The user wants Quick Guide / Help content to come from an **external editable file** so maintainers, contributors, and end users can expand workflow explanations, keep instructions up to date, or translate/customize the guide without modifying `src/gui.py`.

### Proposed Architecture (`src/help_guide.py` + External Markdown File)

#### 1. File Format — Simple Plain-Text Markdown (`.md`)
Use a strict, lightweight Markdown subset (UTF-8, no HTML/JS, no external parser dependency):
- `# <Title>` (dialog title; defaults to `Quick Guide`)
- Leading paragraph before the first `##` (dialog subtitle)
- `## <Section Heading>` followed by section body lines (numbered steps, bullets, notes)

**Why Markdown over JSON:** Non-developers and translators can edit `.md` directly in Notepad or VS Code without breaking quotes/commas/escape sequences, and the file remains cleanly readable on GitHub as well as inside the desktop app.

#### 2. File Location & Non-Destructive Override Layering
Resolve paths relative to `APP_ROOT` (never `Path.cwd()`), mirroring the external-asset convention already documented in `assets/README.md`:

| Priority | Path | Ownership / Purpose |
| :---: | :--- | :--- |
| 1 | `quick_guide.local.md` (or configurable override path in `APP_ROOT`, gitignored) | Optional user-customized / localized guide preserved across `git pull` updates |
| 2 | `assets/help/quick_guide.md` (tracked default external file) | Shipped external default Quick Guide maintained in the repository |
| 3 | Built-in minimal fallback tuple in `src/help_guide.py` | Safety net if both external files are missing, unreadable, empty, or invalid |

*(Note: Exact filename/directory — e.g., `assets/help/quick_guide.md` vs. `docs/help/quick_guide.md` — is left for Project Lead approval.)*

#### 3. Rendering & UX Improvements in `_show_help()`
- **Fix `H-01` immediately** (eliminate `tk.Label(..., pady=(0, 8))`).
- **Recommended widget upgrade:** Render the parsed guide into a read-only (`state="disabled"`), word-wrapped `tk.Text` widget with styled tags (`title`, `subtitle`, `heading`, `body`, `code`, `notice`) + vertical `ttk.Scrollbar`.
  - Native Windows/POSIX mouse-wheel scrolling works everywhere inside the content area without canvas-child event gaps.
  - Users can select and copy CLI commands, regex filter examples, or paths cleanly.
  - Scales smoothly for longer external guides without creating dozens of dynamic `tk.Label` widgets and resize reflow loops.
- **Footer actions:**
  - Source indicator label (e.g., `Source: assets/help/quick_guide.md` or `Built-in fallback`).
  - `Reload` button to re-read external edits live without restarting Kyouka.
  - `Open Help File` button (opens the resolved `.md` file or creates a user override copy on request; uses safe OS file/folder open patterns without shell interpolation).
  - `Close` button + `<Escape>` binding.

#### 4. Safety, Bounds & Failure Handling
- **File-size ceiling:** Reject external help files exceeding a bounded limit (e.g., `256 KiB`) before reading into memory, falling back cleanly with a warning banner so a huge or misconfigured file cannot freeze Tkinter.
- **Section / line caps:** Bound parsed sections (e.g., max 100 sections) and gracefully handle invalid UTF-8 (`UnicodeDecodeError` → log warning + fall back to bundled/built-in guide).
- **Zero silent blank dialog:** If an external file is empty or contains no usable text, display a visible warning banner and render the built-in fallback guide instead of an empty window.
- **No false capability claims (`AGENTS.md` compliance):** The shipped external Quick Guide must accurately cover shipped workflows (Download, Quick Target Presets, Delta Update, Manifests, Local Converter, Master DB Explorer, Unity Inventory/Cross-check, Glossary, Failed Retry, Spine, Settings, Parser Validation Lab CLI) while explicitly keeping unimplemented capabilities (generic asset replacement/repacking, CDB writing) clearly bounded.

#### 5. Planned Regression Test Coverage (Upon Authorization)
- **`H-01` fix test:** Verify `_show_help()` / Quick Guide construction completes without raising `tk.TclError` (no tuple passed to `tk.Label(..., pady=...)`) and builds all sections + footer controls.
- **External loader tests (`tests/test_help_guide.py`):**
  - Parses valid `# Title`, subtitle, and `## Section` Markdown cleanly.
  - Priority resolution: user override takes precedence over shipped default; missing override falls back to shipped default.
  - Missing, empty, unreadable, non-UTF-8, and oversized (`> 256 KiB`) external files fall back safely to the built-in guide with an explicit fallback flag/message.
  - Live `Reload` reflects updated file contents without restarting the app.

---

## 4. Recommended Implementation Split for Project Lead Decision

- **Option A (Recommended — Two Focused PRs):**
  1. **PR 1 (Small P1 Hotfix):** Fix `tk.Label(..., pady=(0, 8))` + mouse-wheel binding in `src/gui.py::_show_help()` with regression test so Quick Guide stops breaking immediately.
  2. **PR 2 (Feature PR):** Introduce `src/help_guide.py`, the shipped external editable `quick_guide.md`, user-override resolution, `Reload` / `Open Help File` footer actions, read-only `tk.Text` rendering, and full unit tests.
- **Option B (Single Focused PR):** Combine the `H-01` fix and external editable Quick Guide implementation into one PR once GPT-6 confirms the preferred external file path (`assets/help/quick_guide.md` vs. `docs/help/quick_guide.md`) and whether `tk.Text` rendering is approved.

---

## 5. Scope & Validation Boundaries

- **Findings & proposal only:** This Draft PR adds only `docs/audits/HELP_QUICK_GUIDE_FINDING_AND_PROPOSAL_2026-12-03.md`.
- **No collisions:** No application source, tests, version metadata (`src/__init__.py`, `README.md`, `LEDGER.md`), `AI_INDEX.md`, or other audit reports (PR #79, #80, #81) are modified.
- **Verification basis:** Static source inspection of `src/gui.py` on `main` (`b6fe5f4340bb5557fd1a1c745e31fe543807be31`) corroborated directly by the user's Windows runtime screenshot (`v1.0.42`, identical `_show_help()` implementation). No local GUI test was executed in this session.
- **Status:** Kept in **Draft** for Project Lead (GPT-6) review, prioritization, and implementation authorization. No merge is requested.
