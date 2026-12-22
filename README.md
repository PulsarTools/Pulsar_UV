# Pulsar UV

**A complete, all-in-one UV editing add-on for Blender 5.0+.**

Pulsar UV brings a streamlined, production-ready UV workflow directly into Blender's UV Editor and 3D Viewport — combining fast mesh auditing, smart packing, texel density management, precision transforms, island stacking, and customizable pie menus in a single unified panel.

---

## Key Features

### UV Audit
* **Live Mesh & UV Diagnostics:** Instantly detect flipped UVs, overlapping islands, zero-area faces, missing UV layers, and out-of-bounds UVs.
* **3D Viewport Overlay:** Visualize stacked and flipped UV islands directly on your 3D mesh in real time.
* **One-Click Fixes:** Automatically unstack overlapped UVs across UDIM tiles or flip inverted islands back into place.

### Tools & Unwrapping
* **Seam Management:** Mark/clear seams, border seams, mirror seams, and angle-based seam generation with the built-in **Angle Helper**.
* **Fast Unwrap & Sharp Edges:** Unwrap selected geometry, mark sharp edges from UV seams, and toggle seam visibility effortlessly.

### Texel Density
* **Get / Set / Match TD:** Sample Texel Density (`px/m`) from any island, apply target densities, or match selected islands to unselected geometry.
* **Live TD Heatmap Overlay:** Real-time GPU viewport overlay color-coding islands against your target Texel Density (`Blue = High`, `Green = Target`, `Red = Low`).
* **TD Groups & Presets:** Organize islands into color-coded Texel Density groups and save/load reusable TD presets across projects.

### Pack
* **Smart Packing Controls:** Pack selected with configurable padding, rotation, and island locking.

### Transform
* **Precision Move, Rotate & Scale:** Step-based UV movement, quick rotation presets (`5°`, `15°`, `22.5°`, `45°`, `90°`, `180°`) with `CW`/`CCW` buttons, and `Local` / `Global` pivot modes.
* **Align, Distribute & Orient:** Align islands or vertices to bounding edges, distribute evenly, orient islands to the nearest axis, or align directly to a selected edge.
* **Randomize & Fit to Bounds:** Add controlled variation to island position, rotation, and scale, or fit islands cleanly into target UV bounds.

### Tweak
* **Gridify & Straighten:** Convert curved quad strips into clean rectangular grids (`Gridify` / `Straighten UVs`) or straighten edge loops (`Straighten Island`).
* **Split & Merge Islands:** Detach selected faces into separate islands (`Split Faces`) or smartly align, scale-match, and stitch shared border edges without distortion (`Merge Islands`).

### Stack & Select
* **Similar Island Stacking:** Automatically detect topologically similar islands, stack them cleanly, or unstack groups on demand.
* **Smart Selection:** Select by Texel Density percentile (`Lowest` / `Highest`) or exact `px/m` value with tolerance sampling (`Eyedropper`), plus boundary, flipped, and overlapped selection tools.

### UV Sets & Checker Map
* **Multi-UV Channel Manager:** Create, rename, reorder, and sync active UV maps across multiple objects simultaneously.
* **One-Click Checker Maps:** Apply checker grids with automatic viewport shading setup and clean restoration upon removal.

### Customizable Pie Menus & Hotkeys
* Fully configurable **3D View** and **UV Editor** pie menus with custom operator slots and JSON settings import/export.

---

## Requirements

* **Blender:** `5.0.0` or newer (tested on Blender `5.2`)
* **License:** GNU General Public License v3.0 or later (`GPL-3.0-or-later`)

---

## Installation

### Quick Installation

1. Download the latest `pulsar_uv-1.0.0.zip` release from the [Releases](https://github.com) page.
2. Drag-and-drop `pulsar_uv-1.0.0.zip` in your Blender window. 

---

### Legacy Installation

1. Download the latest `pulsar_uv-1.0.0.zip` release from the [Releases](https://github.com) page.
2. Open Blender and go to **Edit -> Preferences -> Get Extensions** (or **Add-ons**).
3. Click the drop-down arrow in the top-right corner and choose **Install from Disk...**.
4. Select `pulsar_uv-1.0.0.zip` and enable **Pulsar UV**.
5. Open the **UV Editor**, press **`N`** to open the sidebar, and select the **Pulsar UV** tab.

---

## Support & Feedback

* **GitHub:** [Pulsar_UV](https://github.com/PulsarTools/Pulsar_UV)
* Found a bug or have a feature request? Open an [Issue](https://github.com/PulsarTools/Pulsar_UV/issues/new/choose) on the repository with your Blender version and steps to reproduce.

---

## License & Credits

* **Maintainer: [Pulsar Tools](https://github.com/PulsarTools/)
* **Original Author:** Alexander Belyakov
* **Previous Archive Maintainer:** Ethan Simon-Law (`oRazeD/UVToolkit`)
* **License:** Pulsar UV is free software distributed under the **GNU General Public License v3.0 or later**. See the `LICENSE` file for full details.
