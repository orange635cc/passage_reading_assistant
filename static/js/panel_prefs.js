// r13 面板偏好纯函数（spec AR-51、6.2、design 3.1.3-D）：
// 无 storage 写入；形态与悬浮窗坐标归一化、视口夹取。

export const MODES = ["sidebar", "floating"];
export const DEFAULT_WIDTH = 340;
export const MIN_WIDTH = 280;
export const MAX_WIDTH = 560;
export const POSITION_MARGIN = 8;
export const TOPBAR_HEIGHT = 56;
export const DEFAULT_CORNER = 16;

export function normalizeMode(raw) {
  return raw === "floating" ? "floating" : "sidebar";
}

function normalizePosition(pos) {
  if (!pos || typeof pos !== "object") return null;
  if (!Number.isFinite(pos.x) || !Number.isFinite(pos.y)) return null;
  return { x: pos.x, y: pos.y };
}

export function normalizePanelPrefs(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const collapsed = typeof src.collapsed === "boolean" ? src.collapsed : false;
  let width = Number.isFinite(src.width) ? src.width : DEFAULT_WIDTH;
  width = Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, width));
  return {
    mode: normalizeMode(src.mode),
    collapsed,
    width,
    floatingPosition: normalizePosition(src.floatingPosition),
  };
}

function viewportOf(viewport) {
  return {
    width: viewport && Number.isFinite(viewport.width) ? viewport.width : 0,
    height: viewport && Number.isFinite(viewport.height) ? viewport.height : 0,
  };
}

function sizeOf(size) {
  return {
    width: size && Number.isFinite(size.width) ? size.width : 0,
    height: size && Number.isFinite(size.height) ? size.height : 0,
  };
}

export function clampFloatingPosition(pos, viewport, size) {
  const vp = viewportOf(viewport);
  const box = sizeOf(size);
  const minX = POSITION_MARGIN;
  const minY = Math.max(TOPBAR_HEIGHT, POSITION_MARGIN);
  const maxX = Math.max(minX, vp.width - box.width - POSITION_MARGIN);
  const maxY = Math.max(minY, vp.height - box.height - POSITION_MARGIN);
  let x;
  let y;
  if (!pos || !Number.isFinite(pos.x) || !Number.isFinite(pos.y)) {
    x = vp.width - box.width - DEFAULT_CORNER;
    y = vp.height - box.height - DEFAULT_CORNER;
  } else {
    x = pos.x;
    y = pos.y;
  }
  return {
    x: Math.min(maxX, Math.max(minX, x)),
    y: Math.min(maxY, Math.max(minY, y)),
  };
}

export function defaultFloatingPosition(viewport, size) {
  const vp = viewportOf(viewport);
  const box = sizeOf(size);
  return clampFloatingPosition(
    { x: vp.width - box.width - DEFAULT_CORNER, y: vp.height - box.height - DEFAULT_CORNER },
    vp,
    box
  );
}
export const ORB_DRAG_THRESHOLD = 4;

export function isClickGesture(dx, dy, threshold = ORB_DRAG_THRESHOLD) {
  const limit = Number.isFinite(threshold) && threshold >= 0 ? threshold : ORB_DRAG_THRESHOLD;
  if (!Number.isFinite(dx) || !Number.isFinite(dy)) return false;
  return Math.hypot(dx, dy) <= limit;
}