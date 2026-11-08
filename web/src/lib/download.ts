const API_BASE = import.meta.env.VITE_API_BASE ?? "/api";

/** Prefer API playback_url; fall back to parsing absolute download url. */
export function playbackUrlFromLink(link: { playback_url?: string; url: string }, inline = false): string {
  if (link.playback_url) {
    return link.playback_url;
  }
  const parsed = new URL(link.url, window.location.origin);
  let path = `${parsed.pathname}${parsed.search}`;
  if (inline && !path.includes("inline=")) {
    path += path.includes("?") ? "&inline=true" : "?inline=true";
  }
  return path;
}

/** Full URL for copy / off-site download. */
export function absoluteMediaUrl(pathOrUrl: string): string {
  if (pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://")) {
    return pathOrUrl;
  }
  return `${window.location.origin}${pathOrUrl.startsWith("/") ? "" : "/"}${pathOrUrl}`;
}

export function getToken(): string | null {
  return localStorage.getItem("token");
}

/** execCommand fallback — works in click handlers when Clipboard API is blocked (common on iOS). */
export function copyTextToClipboard(text: string): boolean {
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.top = "0";
  ta.style.left = "0";
  ta.style.width = "2em";
  ta.style.height = "2em";
  ta.style.padding = "0";
  ta.style.border = "none";
  ta.style.outline = "none";
  ta.style.boxShadow = "none";
  ta.style.background = "transparent";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.focus();
  ta.select();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(ta);
  return ok;
}

export async function copyTextToClipboardAsync(text: string): Promise<boolean> {
  if (window.isSecureContext && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // permission or focus
    }
  }
  return copyTextToClipboard(text);
}

export function triggerBrowserDownload(url: string, filename: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}
