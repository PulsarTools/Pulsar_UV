# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]
- **Tooltips, operators feedback, error messages** need some polishing.
- **Checker maps**: Limited checker maps options, need to include support for multiple user maps + saving custom checker map list via preferences.
- **PIE menus:** operators need a proper consolidation pass.
- **Backend:** More cleanup needed on old and unused operators (we're 75% of the way there...)

---

## [v1.0.0](https://github.com/PulsarTools/Pulsar_UV/releases/tag/v1.0.0) - 2026-12-21

### Added
- **Deterministic FFT UV Packer:** Completely revamped original packing engine with a High-Speed NumPy FFT Engine using custom 2D rasterization & FFT cross-correlation packing for fast, deterministic, and crash-free packing.
- **Per-Object & Multi-Object UV Clusters:** Allows to lock islands together during packing by using the setting under `Packing Options`.
- **UDIMs manager:** Exhaustive UDIM manager tool for textures using the UDIMs pipeline, full integration with the new packing engine which allows to pack all udims at once.
- **Enhanced Unwrap operators: Smart UV + and Unfold** - Improved operators over the Blender native `Smart UV project` and `Unwrap`.
- **New Tweak Operators:** UV Cutter / UV Stitcher. Combined with a transform lock and unfold, these operators allow for very quick, intuitive and live UV tweaks.

### Changed
- **Refactored operators to work within Blender 5.0+:** Some operators were still using outdated logic, now they are 100% Blender 5.0+ compatible.
- **General UI cleanup and polish pass:** Extensive UI revamp, harmonized visual style, new toggle buttons and better, more intuitive operators grouping.
- **Revamped Operators behaviour, UX improvements:** Removed unnecessary complexity with certain operators, merged similar operators by exposing settings using `F9` checkboxes.
- **Added object/edit mode compatibility on most operators:** For a quick, easy and user-friendly user experience.
- **Backend:** Operators cleanup, migration to specific `.py` files for a neater repository structure. 
- **Preferences:** Revamped the addon preference interface, with more user settings, keymaps options and new PIE menus structure.

### Removed
- **Operators:** Removed Legacy, deprecated and/or unused operators that were still lingering after previous release.

---

## [v0.9.0](https://github.com/PulsarTools/Pulsar_UV/releases/tag/v0.9.0-beta) - 2026-12-03

### Added
- **Texel Density Panel:** Extensive Texel Density (TD) tools and settings. 
- **Multi-Object TD Groups & Presets:** Added color-coded density groups across multiple objects in Edit Mode, viewport group color visualization (`Show Groups`), and persistent JSON presets (`td_presets.json`) with a default `Hero prop` preset.
- **Dedicated Pack Tab:** Moved UDIM packing to its own panel with `Custom Padding` options to set independent pixel margins for islands and UV borders.
- **UV sets:** Added UV set manager + batch rename UV sets operator that works on single or multiple objects.
- **Smart Sharp:** New operator that allows to smooth seams where the angle is typically very high to ultimately prevent baking errors (seams in baked maps).(Back in the day, this "seam smoothing" was done by hand after having marked seams as sharp. Default value : 120 degrees, user can set any desired value.

### Fixed 
- **Blender 5.0+ Compatibility:** Refactored operators to work crash-free with Blender 5.0+
- **Panels:** Revamped the entire UI, deleted and renamed existing panels for new and upcoming UV tooling.

### Removed
- **Unused panels, operators**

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
