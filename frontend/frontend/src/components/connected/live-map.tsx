"use client";
import { useEffect, useRef, useState } from "react";
import type * as Leaflet from "leaflet";
import "leaflet/dist/leaflet.css";
import { useUiTranslation } from "@/context/LocaleContext";

export type MapPin = {
  id: string;
  lat: number;
  lng: number;
  label: string;
  kind:
    | "one_stop_centre"
    | "hospital"
    | "clinic"
    | "police"
    | "legal"
    | "psychosocial"
    | "support"
    | "person"
    | "you";
};
export const mapColors: Record<MapPin["kind"], string> = {
  one_stop_centre: "#85475f",
  hospital: "#b91c1c",
  clinic: "#15803d",
  police: "#1e3a8a",
  legal: "#4338ca",
  psychosocial: "#7e22ce",
  support: "#b45309",
  person: "#be185d",
  you: "#1d6fe8",
};
export const destinationColor = "#d9480f";

const MAP_ICON_SVGS: Record<MapPin["kind"] | "destination", string> = {
  // Shield / comprehensive care
  one_stop_centre:
    '<path d="M12 21s-7-4.5-7-10V5.5L12 3l7 2.5V11c0 5.5-7 10-7 10Z"/><path d="M9.5 11.5h5M12 9v5"/>',
  // Medical cross
  hospital:
    '<path d="M9 4h6v5h5v6h-5v5H9v-5H4V9h5V4Z"/>',
  // Medical pulse / stethoscope clinic
  clinic:
    '<path d="M4 12h3.5l2.2-5 3.6 10 2.4-5H20"/>',
  // Police badge shield
  police:
    '<path d="M12 3 5 6v5c0 4.8 3 8.8 7 10 4-1.2 7-5.2 7-10V6l-7-3Z"/><path d="m12 8.5 1.1 2.2 2.4.3-1.7 1.7.4 2.4-2.2-1.1-2.2 1.1.4-2.4-1.7-1.7 2.4-.3Z"/>',
  // Legal balance scale
  legal:
    '<path d="M12 4v16M7 20h10M5 8h14M7 8l-2.5 5a2.5 2.5 0 0 0 5 0L7 8Zm10 0-2.5 5a2.5 2.5 0 0 0 5 0L17 8Z"/>',
  // Psychosocial heart
  psychosocial:
    '<path d="M19.5 6.8a4.6 4.6 0 0 0-6.5 0L12 7.8l-1-1a4.6 4.6 0 0 0-6.5 6.5L12 20.5l7.5-7.2a4.6 4.6 0 0 0 0-6.5Z"/>',
  // Support home/shelter
  support:
    '<path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4.5v-5.5h-5V21H5a1 1 0 0 1-1-1v-9.5Z"/>',
  // Walking buddy person
  person:
    '<circle cx="12" cy="7.5" r="3.5"/><path d="M5.5 20a6.5 6.5 0 0 1 13 0"/>',
  // My location beacon dot + crosshairs
  you:
    '<circle cx="12" cy="12" r="4" fill="currentColor"/><circle cx="12" cy="12" r="8"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2"/>',
  // Selected / routed destination flag
  destination:
    '<path d="M6 21V4m0 1h10l-1.8 4L16 13H6"/>',
};

export function MapKindIcon({
  kind,
  size = 13,
}: {
  kind: MapPin["kind"] | "destination";
  size?: number;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.1"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: MAP_ICON_SVGS[kind] }}
    />
  );
}

function createPinElement(
  kind: MapPin["kind"],
  isDestination: boolean,
): HTMLElement {
  const wrapper = document.createElement("div");
  if (kind === "you") {
    wrapper.className = "adey-map-pin adey-map-pin-you";
    wrapper.style.setProperty("--pin-color", mapColors.you);
    wrapper.innerHTML = `<span class="adey-you-pulse"></span><span class="adey-you-core"></span>`;
    return wrapper;
  }
  if (isDestination) {
    wrapper.className = "adey-map-pin adey-map-pin-destination";
    wrapper.style.setProperty("--pin-color", destinationColor);
    wrapper.innerHTML = `<span class="adey-dest-pin"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${MAP_ICON_SVGS[kind]}</svg></span>`;
    return wrapper;
  }
  wrapper.className = "adey-map-pin adey-map-pin-facility";
  wrapper.style.setProperty("--pin-color", mapColors[kind]);
  wrapper.innerHTML = `<span class="adey-facility-dot"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${MAP_ICON_SVGS[kind]}</svg></span>`;
  return wrapper;
}
export function LiveMap({
  center,
  pins,
  onMove,
  onSelect,
  selectedId,
  fitBoundsOnLoad = false,
  routePoints = null,
  routeDashed = false,
  legend = ["hospital", "clinic", "police", "support", "person"],
}: {
  center: { lat: number; lng: number };
  pins: MapPin[];
  onMove?: (point: { lat: number; lng: number }) => void;
  onSelect?: (id: string) => void;
  selectedId?: string | null;
  fitBoundsOnLoad?: boolean;
  routePoints?: [number, number][] | null;
  routeDashed?: boolean;
  legend?: readonly MapPin["kind"][];
}) {
  const tr = useUiTranslation();
  const element = useRef<HTMLDivElement>(null),
    map = useRef<Leaflet.Map | null>(null),
    library = useRef<typeof Leaflet | null>(null),
    prevCenter = useRef(center),
    didFitInitial = useRef(false);
  const callbacks = useRef({ onMove, onSelect });
  const [ready, setReady] = useState(false),
    [failed, setFailed] = useState(false);
  useEffect(() => {
    callbacks.current = { onMove, onSelect };
  }, [onMove, onSelect]);
  useEffect(() => {
    let cancelled = false;
    let resize: ResizeObserver | undefined;
    void import("leaflet")
      .then((L) => {
        if (cancelled || !element.current) return;
        library.current = L;
        const instance = L.map(element.current, {
          scrollWheelZoom: false,
        }).setView([9.03, 38.74], 13);
        map.current = instance;
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
          maxZoom: 19,
          // Send only the site origin, not the private dashboard path, to the tile service.
          referrerPolicy: "origin",
        })
          .on("tileerror", () => setFailed(true))
          .addTo(instance);
        instance.on("moveend", () => {
          const p = instance.getCenter();
          callbacks.current.onMove?.({ lat: p.lat, lng: p.lng });
        });
        resize = new ResizeObserver(() => instance.invalidateSize());
        resize.observe(element.current);
        setReady(true);
      })
      .catch(() => setFailed(true));
    return () => {
      cancelled = true;
      resize?.disconnect();
      map.current?.remove();
      map.current = null;
    };
  }, []);
  useEffect(() => {
    if (!ready || !map.current) return;
    if (routePoints && routePoints.length >= 2) return;
    const changed =
      prevCenter.current.lat !== center.lat ||
      prevCenter.current.lng !== center.lng;
    if (changed || !fitBoundsOnLoad) {
      prevCenter.current = center;
      map.current.setView([center.lat, center.lng], 14);
    }
  }, [ready, center.lat, center.lng, fitBoundsOnLoad, center, routePoints]);
  useEffect(() => {
    const L = library.current,
      instance = map.current;
    if (!ready || !L || !instance || !routePoints || routePoints.length < 2) return;
    const layer = L.layerGroup().addTo(instance);
    L.polyline(routePoints, {
      color: "#fff",
      weight: 8,
      opacity: 0.9,
      lineCap: "round",
      lineJoin: "round",
    }).addTo(layer);
    const routeLine = L.polyline(routePoints, {
      color: "#85475f",
      weight: 5,
      opacity: 0.95,
      dashArray: routeDashed ? "8 8" : undefined,
      lineCap: "round",
      lineJoin: "round",
    }).addTo(layer);
    instance.fitBounds(routeLine.getBounds(), { padding: [44, 44], maxZoom: 16 });
    return () => {
      layer.remove();
    };
  }, [ready, routePoints, routeDashed]);
  useEffect(() => {
    const L = library.current,
      instance = map.current;
    if (!ready || !L || !instance) return;
    const layer = L.layerGroup().addTo(instance);
    for (const pin of pins) {
      const isDestination = pin.id === selectedId && pin.kind !== "you";
      const label = document.createElement("span");
      label.textContent = pin.label;
      const el = createPinElement(pin.kind, isDestination);
      const icon = L.divIcon({
        html: el,
        className: "adey-leaflet-icon",
        iconSize: isDestination ? [36, 44] : pin.kind === "you" ? [28, 28] : [28, 28],
        iconAnchor: isDestination ? [18, 42] : [14, 14],
        tooltipAnchor: isDestination ? [0, -38] : [0, -14],
      });
      L.marker([pin.lat, pin.lng], {
        icon,
        zIndexOffset: isDestination ? 1000 : pin.kind === "you" ? 800 : 100,
      })
        .bindTooltip(label)
        .on("click", () => callbacks.current.onSelect?.(pin.id))
        .addTo(layer);
    }
    if (fitBoundsOnLoad && !didFitInitial.current && !selectedId && pins.length > 0) {
      didFitInitial.current = true;
      const bounds = L.latLngBounds(pins.map((p) => [p.lat, p.lng] as [number, number]));
      instance.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
    }
    return () => {
      layer.remove();
    };
  }, [ready, pins, selectedId, fitBoundsOnLoad]);
  return (
    <>
      <div
        ref={element}
        className="connected-map"
        role="region"
        aria-label={tr("Map")}
      />
      {failed && (
        <p role="status">
          {tr(
            "Map tiles could not load. You can still use the place list below.",
          )}
        </p>
      )}
      <div className="map-legend">
        {pins.some((p) => p.kind === "you") && !legend.includes("you") && (
          <span>
            <i className="map-legend-badge" style={{ background: mapColors.you }}>
              <MapKindIcon kind="you" size={11} />
            </i>
            {tr("My location")}
          </span>
        )}
        {Boolean(selectedId && pins.some((p) => p.id === selectedId && p.kind !== "you")) && (
          <span>
            <i className="map-legend-badge" style={{ background: destinationColor }}>
              <MapKindIcon kind="destination" size={11} />
            </i>
            {tr("Destination")}
          </span>
        )}
        {legend.map(
          (kind) => (
            <span key={kind}>
              <i className="map-legend-badge" style={{ background: mapColors[kind] }}>
                <MapKindIcon kind={kind} size={11} />
              </i>
              {tr.label(
                kind === "person"
                  ? "Trusted people"
                  : kind === "you"
                    ? "My location"
                    : kind,
              )}
            </span>
          ),
        )}
      </div>
    </>
  );
}
