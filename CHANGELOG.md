# Changelog

All notable changes to this project will be documented in this file.

---

## [2.2.0-blender5] - 2026-11-20

### Added
* **Texel Density Panel:** Added Get TD, Set TD, Adjust TD to Unselected, and a real-time 3D Viewport heatmap (`Show TD in Viewport`) based on an independent `Reference TD` value.
* **Multi-Object TD Groups & Presets:** Added color-coded density groups across multiple objects in Edit Mode, viewport group color visualization (`Show Groups`), and persistent JSON presets (`td_presets.json`) with a default `Hero prop` preset.
* **Dedicated Pack Tab:** Moved UDIM packing to its own panel with `Custom Padding` options to set independent pixel margins for islands and UV borders.

### Fixed (Blender 5.0 / 5.2+ Compatibility)
* Migrated UV island and selection detection to native `bmesh` topological checks (`uv_select_vert`, `uv_select_edge`, `uv_select_flush_mode()`).
* **Straighten & Gridify:** Fixed UV explosion issues in `Straighten Island` and isolated `Straighten UVs` / `Gridify` to the active island selection.
* **Orient:** Fixed `Orient Islands` and `Orient to Edge` so rotations apply only to selected islands.
* **Stack & Unstack:** Fixed `Stack Islands`, `Stack Similar Islands`, `Unstack Islands`, and `Unstack Overlapped UVs` to properly separate identical stacked islands without affecting unselected ones.
* **Align & Match:** Fixed vertex unwelding during `Align UV` in vertex mode and restored reference island matching in `Match Islands`.
* **Selection Tools:** Fixed `Select Similar Islands`, `Select Island Border` (added `FACE` mode support), and `Select Flipped Islands`.

---

## UV Toolkit 2.1.5 — What Was Fixed

In Blender 5.0+, legacy UV loop selection properties (`loop[uv].select`, `select_edge`) were replaced by independent vertex, edge, and face selection states. This broke island detection and caused several operators to either fail or affect unselected islands.

### Updated Operators
* **Straighten Island (`straighten_island.py`):** Rewritten with standalone `bmesh` UV island and chain detection. Eliminates reliance on external seam/distribute operators and fixes UV explosion issues.
* **Straighten UVs & Gridify (`straighten.py`):** Isolated UV island detection per active selection mode (`VERTEX`, `EDGE`, `FACE`, `ISLAND`) so operations only affect the selected island.
* **Orient Islands & Orient to Edge (`orient_islands.py`, `orient_to_edge.py`):** Fixed island filtering so rotations only apply to the selected island.
* **Stack Islands & Stack Similar Islands (`stack_islands.py`, `stack_similar_islands.py`):** Replaced cursor-snapping dependencies with direct `bmesh` bounding-box calculations scoped strictly to selected islands.
* **Unstack Islands & Unstack Overlapped UVs (`unstack_islands.py`, `unstack_overlapped_uvs.py`):** Added vertex-to-vertex UV topological checks to properly separate identical stacked islands without affecting unselected ones.
* **Match Islands (`match_islands.py`):** Updated reference island detection and vertex matching to work reliably on stacked islands.
* **Select Similar Islands (`select_similar_islands.py`):** Replaced legacy island parameter checks with topological signature and bounding-box dimension matching.
* **Select Island Border (`select_island_border.py`):** Added support for `FACE` selection mode (automatically switching to `EDGE` mode to display the selected border).
* **Select Flipped Islands (`select_flipped_islands.py`):** Updated `bmesh` selection flushing and added an info notification when no flipped islands are found.
* **Distribute & UV Utils (`distribute.py`, `uv_utils.py`):** Added `uv_select_flush_mode()` synchronization for Blender 5.0+ compatibility.

---

## - Previous Archive Release
* Original archive version maintained by Ethan Simon-Law (`oRazeD/UVToolkit`), based on Alexander Belyakov's UV Toolkit.

## Original Repository Notes (v2.1.0 – v2.1.4)

### Synopsis
This repository is a re-upload of UV Toolkit, a paid Blender add-on originally created by Alexander Belyakov. Unfortunately, the add-on is no longer available for purchase through online stores, making arguably one of the best generic UV add-ons inaccessible to new users.

Version 2.1.0 of UV Toolkit was the latest version we had access to, if there are any newer versions known do feel free to submit it as a pull request or reach out to ethan.simon.3d@gmail.com for it to be implemented.

*Ethan note: As a tool dev I am entirely qualified to maintain any bug reports, pull requests, or otherwise sent in but it's unlikely that I'll be making any improvements or new additions to the tools functionality. This page ultimately exists for archival reasons.*

### Acknowledgements
Please note that this repository may be removed or made private if/when Alex reinstates their storefronts, as the aim of this page is not to undermine the paid nature of the add-on but rather to provide a tool no longer accessible through conventional methods. Additionally, this repository is well within the rights of GPL licensing to be created, but as stated earlier respect to the tool developer will be upheld in the event of the store pages returning. All help, resource, and original store page links for this tool can be found within the `Help/Links` tab in the add-on preferences after installing.
