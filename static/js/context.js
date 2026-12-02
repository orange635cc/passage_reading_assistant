export const bus = {
  navigate: () => {},
  refreshStatus: async () => {},
  setBatch: () => {},
  getBatchId: () => null,
};

export function configureBindings(bindings) {
  Object.keys(bindings || {}).forEach((key) => {
    if (Object.prototype.hasOwnProperty.call(bus, key)) {
      bus[key] = bindings[key];
    }
  });
}