export function storageLocationLabel(loc: string): string {
  switch (loc) {
    case "local":
      return "仅本地";
    case "r2":
      return "仅云端";
    case "both":
      return "本地+云端";
    default:
      return loc;
  }
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(2)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`;
}
