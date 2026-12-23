// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The speeds, drawn inside the vector basemap: over its sea, under its
 * coastline and its names, and cut by its own land.
 *
 * The images end in steps of 250 m to 3 km, some of them on land. The basemap
 * has no land polygon to lay over them, only water ones, so the water itself
 * is made the stencil, in the alpha channel of the picture being drawn:
 *
 * 1. a first layer, under the water, sets alpha to 0 everywhere;
 * 2. the water puts it back to 1 where it is, islets and rias included;
 * 3. the speeds are blended by that alpha, so none reaches the land, and
 *    alpha is set back to 1 for the layers that follow.
 *
 * Every pixel keeps the value of its cell up to the limit between two
 * sources: no blend, no smoothing when zoomed in. Zoomed out, where several
 * cells share a point of the screen, it is their mean. From close, a thin line
 * goes around each cell: that is what 250 m or 8 km look like.
 */

import type { CustomLayerInterface, CustomRenderMethodInput, Map as MaplibreMap } from "maplibre-gl";
import type { ThemeMode } from "../design/useTheme";
import { decodePixel, isUnknown, mercatorX, mercatorY } from "../domain/tidalRaster";
import { rampBytes, type SpeedRaster } from "./speedRasters";

const VERTEX = `#version 300 es
uniform vec4 u_corners[4];
out vec2 v_uv;
void main() {
  v_uv = vec2(gl_VertexID & 1, gl_VertexID >> 1);
  gl_Position = u_corners[gl_VertexID];
}`;

// Red is the value, green says there is one: their ratio is the mean of the
// cells that have one, whatever the zoom. Blue says that the server answers
// there without knowing the current: no part in the mean, and the bare sea
// over the sources below where no cell beside has a value.
const FRAGMENT = `#version 300 es
precision highp float;
uniform sampler2D u_values;
uniform sampler2D u_ramp;
uniform vec4 u_lat;   // Mercator angle of the north and the south edge, latitude of the north edge, its span
uniform vec2 u_cells; // columns and rows of cells, 0 without a grid
uniform vec3 u_ink;
in vec2 v_uv;
out vec4 color;

// The image has even rows of Mercator, the grid even rows of latitude.
float latitude(float m) { return 2.0 * atan(exp(m)) - 1.5707963; }
float mercator(float lat) { return log(tan(0.7853982 + lat / 2.0)); }

void main() {
  vec2 at = v_uv;
  float line = 0.0;
  if (u_cells.y > 0.0) {
    vec2 grid = u_cells * vec2(v_uv.x, (u_lat.z - latitude(mix(u_lat.x, u_lat.y, v_uv.y))) / u_lat.w);
    vec2 perPixel = fwidth(grid);
    float widest = max(perPixel.x, perPixel.y);
    if (widest < SHOWN) {
      vec2 centre = floor(grid) + 0.5;
      float m = mercator(u_lat.z - centre.y / u_cells.y * u_lat.w);
      at = vec2(centre.x / u_cells.x, (m - u_lat.x) / (u_lat.y - u_lat.x));
      vec2 edge = min(fract(grid), 1.0 - fract(grid)) / perPixel;
      line = (1.0 - smoothstep(0.35, 0.95, min(edge.x, edge.y))) * (1.0 - smoothstep(FULL, SHOWN, widest));
    }
  }
  vec3 cell = line > 0.0 || at != v_uv ? textureLod(u_values, at, 0.0).rgb : texture(u_values, v_uv).rgb;
  if (max(cell.g, cell.b) < 0.02) discard;
  int value = cell.g < 0.02 ? UNKNOWN : int(cell.r / cell.g * 255.0 + 0.5);
  vec4 speed = texelFetch(u_ramp, ivec2(value, 0), 0);
  if (speed.a == 0.0) discard;
  color = vec4(mix(speed.rgb, u_ink, line * 0.28), 1.0);
}`;

/** The outline of the cells comes in when one is this many pixels of the
    screen across, and is whole at twice that. */
const CELL_SHOWN_PX = 7;
/** What a coastal atlas holds where the current is unknown: see ``isUnknown``. */
const UNKNOWN = 1;
const FRAGMENT_SOURCE = FRAGMENT.replaceAll("UNKNOWN", String(UNKNOWN)).replaceAll("SHOWN", (1 / CELL_SHOWN_PX).toFixed(4)).replaceAll("FULL", (0.5 / CELL_SHOWN_PX).toFixed(4));
/** The outline darkens on the light theme, lightens on the dark one. */
const OUTLINE: Record<ThemeMode, [number, number, number]> = { light: [0.12, 0.09, 0.3], dark: [0.85, 0.83, 1] };

function compile(gl: WebGL2RenderingContext): WebGLProgram | null {
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT_SOURCE]] as const) {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  return gl.getProgramParameter(program, gl.LINK_STATUS) ? program : null;
}

function texture(gl: WebGL2RenderingContext, min: number): WebGLTexture {
  const made = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, made);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, min);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  return made;
}

interface Drawn {
  values: WebGLTexture;
  ramp: WebGLTexture;
  /** Its four corners in Mercator: north-west, north-east, south-west, south-east. */
  corners: [number, number][];
  lat: [number, number, number, number];
  cells: [number, number];
}

function upload(gl: WebGL2RenderingContext, raster: SpeedRaster, theme: ThemeMode): Drawn {
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
  const { width, height, values: cells } = raster;
  const unknown = isUnknown(raster.entry, decodePixel(UNKNOWN, raster.entry.scale) ?? 0);
  const texels = new Uint8Array(cells.length * 3);
  for (let i = 0; i < cells.length; i++) {
    if (!cells[i]) continue;
    if (unknown && cells[i] === UNKNOWN) {
      texels[i * 3 + 2] = 255;
      continue;
    }
    texels[i * 3] = cells[i];
    texels[i * 3 + 1] = 255;
  }
  const values = texture(gl, gl.LINEAR_MIPMAP_LINEAR);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB8, width, height, 0, gl.RGB, gl.UNSIGNED_BYTE, texels);
  gl.generateMipmap(gl.TEXTURE_2D);
  const ramp = texture(gl, gl.NEAREST);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 256, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, rampBytes(raster.entry, theme));
  const [[south, west], [north, east]] = raster.bounds;
  const [x0, x1, y0, y1] = [mercatorX(west), mercatorX(east), mercatorY(north), mercatorY(south)];
  const rad = (deg: number) => (deg * Math.PI) / 180;
  const angle = (deg: number) => Math.log(Math.tan(Math.PI / 4 + rad(deg) / 2));
  return {
    values,
    ramp,
    corners: [[x0, y0], [x1, y0], [x0, y1], [x1, y1]],
    lat: [angle(north), angle(south), rad(north), rad(north - south)],
    cells: raster.entry.rows ? [width, raster.entry.rows] : [0, 0],
  };
}

/** Corners on the screen, worked out in double precision: in the shader, a
    whole atlas seen from close would shake. */
function onScreen(m: ArrayLike<number>, corners: Drawn["corners"]): Float32Array {
  return new Float32Array(corners.flatMap(([x, y]) => [0, 1, 2, 3].map((k) => m[k] * x + m[4 + k] * y + m[12 + k])));
}

/** Adds the speeds to a style, right over its ``water`` layer, which must be
    a hair short of opaque: MapLibre paints an opaque one ahead of the others,
    and the order above would not hold. Hands back the id of the layer. */
export function addSpeedLayer(map: MaplibreMap, water: string, theme: ThemeMode, rasters: () => readonly SpeedRaster[]): string {
  // MapLibre carries a layer of ours over to the style of the other theme,
  // with the colours it had.
  for (const id of ["current-speeds-land", "current-speeds"]) if (map.getLayer(id)) map.removeLayer(id);
  const order = map.getLayersOrder();
  const above = order[order.indexOf(water) + 1];

  const setAlpha = (gl: WebGLRenderingContext | WebGL2RenderingContext, alpha: number) => {
    gl.colorMask(false, false, false, true);
    gl.clearColor(0, 0, 0, alpha);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.colorMask(true, true, true, true);
  };
  const land: CustomLayerInterface = { id: "current-speeds-land", type: "custom", render: (gl) => setAlpha(gl, 0) };

  let program: WebGLProgram | null = null;
  // Kept by image: the parts of the world come in as the reader goes there.
  const drawn = new Map<SpeedRaster, Drawn>();
  const speeds: CustomLayerInterface = {
    id: "current-speeds",
    type: "custom",
    onAdd: (_map, gl) => {
      program = compile(gl as WebGL2RenderingContext);
      drawn.clear();
    },
    onRemove: (_map, gl) => {
      for (const d of drawn.values()) [d.values, d.ramp].forEach((t) => gl.deleteTexture(t));
      gl.deleteProgram(program);
      drawn.clear();
    },
    render: (context, { defaultProjectionData }: CustomRenderMethodInput) => {
      const gl = context as WebGL2RenderingContext;
      const shown = rasters();
      for (const r of program ? shown : []) if (!drawn.has(r)) drawn.set(r, upload(gl, r, theme));
      if (program && shown.length) {
        gl.useProgram(program);
        gl.bindVertexArray(null);
        gl.disable(gl.DEPTH_TEST);
        gl.disable(gl.CULL_FACE);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.DST_ALPHA, gl.ONE_MINUS_DST_ALPHA);
        gl.colorMask(true, true, true, false);
        gl.uniform1i(gl.getUniformLocation(program, "u_values"), 0);
        gl.uniform1i(gl.getUniformLocation(program, "u_ramp"), 1);
        const corners = gl.getUniformLocation(program, "u_corners");
        const lat = gl.getUniformLocation(program, "u_lat");
        const cells = gl.getUniformLocation(program, "u_cells");
        gl.uniform3fv(gl.getUniformLocation(program, "u_ink"), OUTLINE[theme]);
        for (const r of shown) {
          const d = drawn.get(r)!;
          gl.activeTexture(gl.TEXTURE1);
          gl.bindTexture(gl.TEXTURE_2D, d.ramp);
          gl.activeTexture(gl.TEXTURE0);
          gl.bindTexture(gl.TEXTURE_2D, d.values);
          gl.uniform4fv(lat, d.lat);
          gl.uniform2fv(cells, d.cells);
          gl.uniform4fv(corners, onScreen(defaultProjectionData.mainMatrix, d.corners));
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        }
      }
      setAlpha(gl, 1);
    },
  };
  map.addLayer(land, water);
  map.addLayer(speeds, above);
  return speeds.id;
}
