import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";

/** Opens a Server-Sent Events connection for one job and calls `onEvent`
 *  when the backend saves new job events. The browser's EventSource
 *  reconnects by itself if the connection drops (e.g. backend restart).
 *
 *  DEBOUNCING: Amber often saves several events within a second. Instead of
 *  reloading the whole job once per event, we wait until events have been
 *  quiet for `debounceMs`, then reload once for the whole burst. A max wait
 *  makes sure a long burst still refreshes the screen regularly. */
export function useJobStream(jobId: string | undefined, enabled: boolean, onEvent: () => void,
                             debounceMs = 300, maxWaitMs = 1500) {
  const [connected, setConnected] = useState(false);
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    if (!jobId || !enabled) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let firstPending: number | null = null; // when the current burst started

    const fire = () => {
      timer = undefined;
      firstPending = null;
      handler.current();
    };

    const source = new EventSource(api.jobStreamUrl(jobId));
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.onmessage = () => {
      const now = Date.now();
      firstPending ??= now;
      if (timer) clearTimeout(timer);
      // fire after a quiet period, but never later than maxWait after the burst began
      const wait = Math.min(debounceMs, Math.max(0, firstPending + maxWaitMs - now));
      timer = setTimeout(fire, wait);
    };
    return () => {
      if (timer) clearTimeout(timer);
      source.close();
      setConnected(false);
    };
  }, [jobId, enabled, debounceMs, maxWaitMs]);

  return connected;
}
