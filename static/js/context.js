export const bus = {
  navigate: () => {},
  refreshStatus: async () => {},
  setBatch: () => {},
  getBatchId: () => null,
  // r11：两层路由扩展键（configureBindings 白名单同步受控注入）
  goHome: () => {},
  openBatch: () => {},
  switchTab: () => {},
  openSettings: () => {},
  getRoute: () => ({}),
};

export function configureBindings(bindings) {
  Object.keys(bindings || {}).forEach((key) => {
    if (Object.prototype.hasOwnProperty.call(bus, key)) {
      bus[key] = bindings[key];
    }
  });
}