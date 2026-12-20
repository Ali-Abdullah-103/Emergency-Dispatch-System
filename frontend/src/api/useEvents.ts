import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { eventsWebSocketUrl, type ApiEventMessage } from "./client";
import { queryKeys } from "./queries";

export type ConnectionStatus = "connecting" | "open" | "closed";

export interface ServedFlash {
  requestId: number;
  incidentId: string;
  unit: string;
  remaining: number;
  timestamp: number;
}

export function useEventStream() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [lastEvent, setLastEvent] = useState<ApiEventMessage | null>(null);
  const [servedFlashes, setServedFlashes] = useState<ServedFlash[]>([]);

  useEffect(() => {
    let active = true;
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (!active) {
        return;
      }
      setStatus("connecting");
      socket = new WebSocket(eventsWebSocketUrl());

      socket.onopen = () => {
        if (active) {
          setStatus("open");
        }
      };

      socket.onmessage = (raw) => {
        if (!active) {
          return;
        }
        try {
          const event = JSON.parse(String(raw.data)) as ApiEventMessage;
          setLastEvent(event);
          if (
            event.kind === "unit_assigned" ||
            event.kind === "unit_released"
          ) {
            void qc.invalidateQueries({ queryKey: queryKeys.fleet });
            void qc.invalidateQueries({ queryKey: queryKeys.incidents });
          } else if (
            event.kind === "bed_reserved" ||
            event.kind === "bed_released"
          ) {
            void qc.invalidateQueries({ queryKey: queryKeys.hospitals });
            void qc.invalidateQueries({ queryKey: queryKeys.incidents });
          } else if (
            event.kind === "pending_enqueued" ||
            event.kind === "pending_cancelled"
          ) {
            void qc.invalidateQueries({ queryKey: queryKeys.pending });
          } else if (event.kind === "pending_served") {
            void qc.invalidateQueries({ queryKey: queryKeys.pending });
            void qc.invalidateQueries({ queryKey: queryKeys.fleet });
            void qc.invalidateQueries({ queryKey: queryKeys.incidents });
            const requestId = Number(event.data.request_id ?? 0);
            const incidentId = String(event.data.incident_id ?? "");
            const unit = String(event.data.unit ?? "");
            const remaining = Number(event.data.remaining ?? 0);
            const timestamp = Date.now();
            setServedFlashes((prev) => [
              { requestId, incidentId, unit, remaining, timestamp },
              ...prev.slice(0, 4),
            ]);
          } else if (event.kind === "rule_approved") {
            void qc.invalidateQueries({ queryKey: queryKeys.rules });
            void qc.invalidateQueries({ queryKey: queryKeys.health });
          }
        } catch {
          // Ignore malformed payloads.
        }
      };

      socket.onclose = () => {
        if (!active) {
          return;
        }
        setStatus("closed");
        reconnectTimer = setTimeout(connect, 2000);
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();

    return () => {
      active = false;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
      }
      socket?.close();
    };
  }, [qc]);

  return { status, lastEvent, servedFlashes };
}
