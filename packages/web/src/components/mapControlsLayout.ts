// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Geometry of the round controls laid over the maps, in one place (#579,
 * #470). They form one column along the right edge of the map: the zoom
 * buttons at the top (mouse and trackpad only), the locate button at the
 * bottom. The sea marks have no button there: they are a setting. Everything else on the map either keeps
 * out of that column (the hints, the framing of a route) or gives the map
 * the height the column needs (the drawer of the planner).
 *
 * The Tailwind classes that place each control repeat these values as
 * literals (`right-3`, `top-[68px]`, `bottom-4`): Tailwind reads them from
 * the source, it cannot compute them.
 *
 * On every page with a map (the explorer, the planner, the comparison), the map runs under the status
 * bar and a bar of controls floats over its top (`MapTopBar`). The column
 * then hangs from the bottom of that bar rather than from the top of the
 * map, and its places depend on the safe-area insets, which only CSS knows:
 * they are the `.ow-chrome-*` rules of index.css, the same geometry in CSS
 * variables. `.ow-chrome-right` lines the column up under the bar's right
 * button (12 px from the edge on a phone, 18 px from lg up, under a 52 px
 * button 16 px from the edge), `.ow-chrome-slot-1` is its place right under
 * the bar (the zoom buttons, on every map). The comparison has no locate
 * button: its bottom slot frames the compared spots again, 16 px above the
 * sheet over the map. On the planner from lg up, a panel floats over the right
 * of the map: the page publishes the width it covers as
 * `--ow-map-cover-right`, and the column stands just left of it, the search
 * and the hints centred on the rest (`.ow-plan-body`, `.ow-map-hint`). The
 * framing of a route measures the panel itself (`PlanMap` `rightInsetRef`).
 *
 * The bottom left corner of the planner's map is the plan's on a phone: its
 * two pills (`PlanMapActions`, `.ow-plan-actions` in index.css) stand there
 * level with the locate button, 16 px above the drawer, as far from the left
 * edge as the bar's menu button. They fold to their icons when the map runs
 * shorter than `PILLS_COMPACT_BELOW_PX`.
 */

/** Distance of the column from the right edge on a phone (`right-3`). */
const INSET_PX = 12;
/** A round control (`w-12 h-12`). */
const CONTROL_PX = 48;
/** Air between two controls, and between the column and anything beside it. */
const GAP_PX = 8;
/** The locate button sits this far above the bottom edge (`bottom-4`). */
const LOCATE_BOTTOM_PX = 16;

/** Width kept free along the right edge of the map on a phone: the column
    and its air. The hints keep out of it (`.ow-map-hint`), and so does the
    framing of a route. */
const MAP_CONTROLS_GUTTER_PX = INSET_PX + CONTROL_PX + GAP_PX;

/**
 * The same width as laid out now, read from the variables the column is
 * placed by (`--ow-chrome-side`, `--ow-chrome-size` in index.css): 68 px on
 * a phone, 74 from lg up, where the column stands 18 px from the edge (or
 * from the panel floating over the map). Falls back to the phone's value
 * where no stylesheet is applied.
 */
export function mapControlsGutterPx(): number {
  if (typeof document === "undefined") return MAP_CONTROLS_GUTTER_PX;
  const style = getComputedStyle(document.documentElement);
  const side = parseFloat(style.getPropertyValue("--ow-chrome-side"));
  const size = parseFloat(style.getPropertyValue("--ow-chrome-size"));
  if (!Number.isFinite(side) || !Number.isFinite(size)) return MAP_CONTROLS_GUTTER_PX;
  return side + (size - CONTROL_PX) / 2 + CONTROL_PX + GAP_PX;
}

/** What the zoom buttons need under them, down to the bottom of the map:
    the air, the locate button and its distance to the edge. Shorter, they
    stand down (`MapZoomButtons` `clearanceBelow`). Their top is measured
    where it is, since it hangs from the bar over the map. */
export const ZOOM_CLEARANCE_BELOW_PX = GAP_PX + CONTROL_PX + LOCATE_BOTTOM_PX;

/** The zoom group itself (`MapZoomButtons`): two 44 px halves, the hairline
    between them and its border. On the comparison, whose sheet runs over
    the map rather than shortening it, the page sets the group aside when
    the strip between the bar and the sheet is shorter than this and the
    clearance above. */
export const ZOOM_GROUP_PX = 2 * 44 + 1 + 2;

/* The least height of the planner's map, which holds the bar over it, the
   first slot of the column and the locate button one above the other without
   touching,
   is `.ow-map-min-height` in index.css: it depends on the safe-area insets. */
