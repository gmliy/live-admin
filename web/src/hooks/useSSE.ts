import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getToken } from "../lib/api";

export function useSSE() {
  const qc = useQueryClient();
  useEffect(() => {
    const token = getToken();
    if (!token) return;
    const url = `/events?token=${encodeURIComponent(token)}`;
    const es = new EventSource(url);
    es.onmessage = (ev) => {
      try {
        const payload = JSON.parse(ev.data);
        const t = payload.type as string;
        if (t.startsWith("file.") || t.startsWith("upload.")) {
          qc.invalidateQueries();
        }
      } catch {
        /* ignore */
      }
    };
    return () => es.close();
  }, [qc]);
}
