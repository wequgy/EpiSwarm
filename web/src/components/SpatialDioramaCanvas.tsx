import React, { useEffect, useMemo, useState } from 'react';
import { Play, Pause, RotateCcw, Layers, MapPin, Activity, Users } from 'lucide-react';

export interface SpatialAreaItem {
  area_id: string;
  name: string;
  population: number;
  arrival_day: number;
  peak_day: number;
  hospital_strain_day: number | null;
  attack_rate: number;
  status: string;
}

interface SpatialDioramaCanvasProps {
  areas: SpatialAreaItem[];
  firstHitArea?: string;
  firstHitDay?: number;
}

type LayerMode = 'wavefront' | 'strain' | 'population';

// 3-tone isometric shading helper
function shadeHex(hex: string, factor: number): string {
  const clean = hex.replace('#', '');
  const r = Math.min(255, Math.max(0, Math.round(parseInt(clean.slice(0, 2), 16) * factor)));
  const g = Math.min(255, Math.max(0, Math.round(parseInt(clean.slice(2, 4), 16) * factor)));
  const b = Math.min(255, Math.max(0, Math.round(parseInt(clean.slice(4, 6), 16) * factor)));
  return `rgb(${r}, ${g}, ${b})`;
}

export const SpatialDioramaCanvas: React.FC<SpatialDioramaCanvasProps> = ({
  areas,
  firstHitArea,
  firstHitDay = 0,
}) => {
  const maxDay = useMemo(() => {
    let m = 1;
    for (const a of areas) {
      if (typeof a.peak_day === 'number') m = Math.max(m, a.peak_day);
      if (typeof a.arrival_day === 'number') m = Math.max(m, a.arrival_day);
      if (typeof a.hospital_strain_day === 'number') m = Math.max(m, a.hospital_strain_day);
    }
    return Math.max(10, m + 5);
  }, [areas]);

  const [selectedDay, setSelectedDay] = useState<number>(maxDay);
  const [playing, setPlaying] = useState<boolean>(false);
  const [layerMode, setLayerMode] = useState<LayerMode>('wavefront');
  const [selectedAreaId, setSelectedAreaId] = useState<string | null>(firstHitArea || areas[0]?.area_id || null);

  useEffect(() => {
    setSelectedDay(maxDay);
  }, [maxDay]);

  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => {
      setSelectedDay((d) => {
        if (d >= maxDay) {
          setPlaying(false);
          return maxDay;
        }
        return d + 1;
      });
    }, 180);
    return () => clearInterval(t);
  }, [playing, maxDay]);

  const maxPop = useMemo(() => Math.max(1, ...areas.map((a) => a.population || 0)), [areas]);
  const maxAr = useMemo(() => Math.max(0.01, ...areas.map((a) => a.attack_rate || 0)), [areas]);

  // Arrange areas on a balanced isometric grid in painter's order (back-to-front: row + col ascending)
  const isoNodes = useMemo(() => {
    const n = areas.length;
    const cols = Math.max(2, Math.ceil(Math.sqrt(n * 1.35)));
    const tileW = 54;
    const tileH = 28;
    const originX = 420;
    const originY = 76;

    const nodes = areas.map((area, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const cx = originX + (col - row) * (tileW * 0.72);
      const cy = originY + (col + row) * (tileH * 0.72);

      // Height driven by real data (population or attack rate)
      const popRatio = (area.population || 0) / maxPop;
      const arRatio = (area.attack_rate || 0) / maxAr;
      const height =
        layerMode === 'population'
          ? 18 + popRatio * 74
          : 16 + arRatio * 56 + popRatio * 20;

      // Color driven by real simulation timing & selectedDay
      let baseColor = '#94A3B8'; // unreached / baseline lavender-grey
      const hasArrived = area.status !== 'No Local Transmission' && selectedDay >= area.arrival_day;
      const isStrained = typeof area.hospital_strain_day === 'number' && area.hospital_strain_day > 0 && selectedDay >= area.hospital_strain_day;
      const isPeak = hasArrived && selectedDay >= area.peak_day;

      if (layerMode === 'wavefront') {
        if (area.area_id === firstHitArea && selectedDay >= firstHitDay) {
          baseColor = '#DBEAFE'; // signature Lime origin
        } else if (isPeak) {
          baseColor = '#D65C68'; // peak crimson
        } else if (hasArrived) {
          baseColor = '#2563EB'; // active wavefront periwinkle
        }
      } else if (layerMode === 'strain') {
        if (isStrained) {
          baseColor = '#D65C68';
        } else if (hasArrived) {
          baseColor = '#D69A35';
        }
      } else {
        baseColor = popRatio > 0.65 ? '#2563EB' : popRatio > 0.35 ? '#A8A9FE' : '#94A3B8';
      }

      return {
        area,
        row,
        col,
        cx,
        cy,
        height,
        baseColor,
        hasArrived,
      };
    });

    // Painter's order: sort by (row + col) ascending so back tiles render before front tiles
    return nodes.sort((a, b) => a.row + a.col - (b.row + b.col));
  }, [areas, maxPop, maxAr, layerMode, selectedDay, firstHitArea, firstHitDay]);

  const originNode = isoNodes.find((n) => n.area.area_id === firstHitArea) || isoNodes[0];
  const selectedNode = isoNodes.find((n) => n.area.area_id === selectedAreaId) || originNode;

  const activeInfectedAreas = isoNodes.filter((n) => n.hasArrived).length;

  return (
    <div className="surface-hero-dark rounded-2xl overflow-hidden">
      {/* Command Header */}
      <div className="px-6 py-4 bg-white/[0.03] border-b border-white/10 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-[#DBEAFE] shadow-[0_0_10px_#DBEAFE]" />
            <h3 className="text-sm font-semibold text-white tracking-tight">
              Isometric Spatial Propagation Diorama
            </h3>
            <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-white/10 border border-white/15 text-[#DBEAFE]">
              Day {selectedDay} / {maxDay}
            </span>
          </div>
          <p className="text-[11px] text-[#A8A5B8] mt-0.5">
            Extruded by population &amp; attack rate · {activeInfectedAreas} of {areas.length} sectors reached by Day {selectedDay}
          </p>
        </div>

        {/* Layer Switcher */}
        <div className="flex items-center gap-1 p-1 rounded-full bg-black/30 border border-white/10">
          {[
            { id: 'wavefront', label: 'Wavefront', icon: Activity },
            { id: 'strain', label: 'Clinical Strain', icon: Layers },
            { id: 'population', label: 'Population Mass', icon: Users },
          ].map((l) => {
            const Icon = l.icon;
            const active = layerMode === l.id;
            return (
              <button
                key={l.id}
                onClick={() => setLayerMode(l.id as LayerMode)}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-medium transition-colors ${
                  active ? 'bg-[#DBEAFE] text-[#0F172A] font-semibold' : 'text-[#94A3B8] hover:text-white'
                }`}
              >
                <Icon className="w-3 h-3" />
                <span>{l.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Spatial Canvas + Selected Sector Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-4">
        <div
          className="lg:col-span-3 relative min-h-[380px] flex items-center justify-center p-4 overflow-hidden"
          style={{
            background:
              'radial-gradient(circle at 50% 45%, rgba(138, 139, 254, 0.14) 0%, rgba(18, 19, 27, 0.96) 72%)',
          }}
        >
          <svg
            viewBox="0 0 840 430"
            className="w-full h-full max-h-[420px] select-none"
            role="img"
            aria-label="Isometric Spatial Epidemic Diorama"
          >
            <defs>
              <pattern id="isoGrid" width="36" height="36" patternUnits="userSpaceOnUse">
                <path d="M 36 0 L 0 0 0 36" fill="none" stroke="rgba(208, 205, 219, 0.12)" strokeWidth="0.7" />
              </pattern>
            </defs>
            <rect width="840" height="430" fill="url(#isoGrid)" opacity="0.6" />

            {/* Wavefront arc connections from origin to arrived sectors */}
            {layerMode === 'wavefront' &&
              originNode &&
              isoNodes
                .filter((n) => n.hasArrived && n.area.area_id !== originNode.area.area_id)
                .slice(0, 14)
                .map((n) => (
                  <path
                    key={`arc-${n.area.area_id}`}
                    d={`M ${originNode.cx} ${originNode.cy - originNode.height} Q ${(originNode.cx + n.cx) / 2} ${
                      Math.min(originNode.cy - originNode.height, n.cy - n.height) - 36
                    } ${n.cx} ${n.cy - n.height}`}
                    fill="none"
                    stroke="#2563EB"
                    strokeWidth="1.2"
                    strokeDasharray="3 3"
                    opacity="0.55"
                  />
                ))}

            {/* Extruded Isometric Sector Columns */}
            {isoNodes.map((n) => {
              const rx = 24;
              const ry = 12;
              const h = n.height;
              const topY = n.cy - h;
              const isSelected = selectedNode?.area.area_id === n.area.area_id;

              const topColor = shadeHex(n.baseColor, 1.06);
              const leftColor = shadeHex(n.baseColor, 0.88);
              const rightColor = shadeHex(n.baseColor, 0.72);

              return (
                <g
                  key={n.area.area_id}
                  onClick={() => setSelectedAreaId(n.area.area_id)}
                  className="cursor-pointer transition-opacity"
                >
                  {/* Ground shadow */}
                  <polygon
                    points={`${n.cx},${n.cy - ry + 3} ${n.cx + rx},${n.cy + 3} ${n.cx},${n.cy + ry + 3} ${n.cx - rx},${n.cy + 3}`}
                    fill="rgba(15,15,15,0.08)"
                  />
                  {/* Left face */}
                  <polygon
                    points={`${n.cx - rx},${topY} ${n.cx},${topY + ry} ${n.cx},${n.cy + ry} ${n.cx - rx},${n.cy}`}
                    fill={leftColor}
                    stroke={isSelected ? '#0F172A' : 'rgba(15,15,15,0.14)'}
                    strokeWidth={isSelected ? 1.5 : 0.6}
                  />
                  {/* Right face */}
                  <polygon
                    points={`${n.cx},${topY + ry} ${n.cx + rx},${topY} ${n.cx + rx},${n.cy} ${n.cx},${n.cy + ry}`}
                    fill={rightColor}
                    stroke={isSelected ? '#0F172A' : 'rgba(15,15,15,0.14)'}
                    strokeWidth={isSelected ? 1.5 : 0.6}
                  />
                  {/* Top face */}
                  <polygon
                    points={`${n.cx},${topY - ry} ${n.cx + rx},${topY} ${n.cx},${topY + ry} ${n.cx - rx},${topY}`}
                    fill={topColor}
                    stroke={isSelected ? '#0F172A' : 'rgba(15,15,15,0.18)'}
                    strokeWidth={isSelected ? 1.8 : 0.7}
                  />
                  {isSelected && (
                    <circle cx={n.cx} cy={topY - ry - 7} r="3.5" fill="#DBEAFE" stroke="#0F172A" strokeWidth="1.2" />
                  )}
                </g>
              );
            })}
          </svg>

          {/* Legend */}
          <div className="absolute bottom-3 left-4 flex flex-wrap items-center gap-3 px-3 py-1.5 rounded-full bg-[#12131A]/90 backdrop-blur-md border border-white/15 text-[10px] font-medium text-[#94A3B8]">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#DBEAFE]" />
              Origin Sector
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#2563EB]" />
              Wavefront Active
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#D65C68]" />
              Peak / Strain
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-[#94A3B8]" />
              Unreached
            </span>
          </div>
        </div>

        {/* Selected Sector Inspector */}
        <div className="border-t lg:border-t-0 lg:border-l border-white/10 bg-[#14151D]/90 p-5 flex flex-col justify-between space-y-4">
          {selectedNode ? (
            <div className="space-y-4">
              <div>
                <div className="flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider text-[#A8A5B8]">
                  <MapPin className="w-3 h-3 text-[#2563EB]" />
                  <span>{selectedNode.area.area_id}</span>
                </div>
                <h4 className="text-base font-semibold text-white mt-0.5">{selectedNode.area.name}</h4>
                <span className="inline-block mt-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-white/10 text-[#DBEAFE] border border-white/15">
                  {selectedNode.area.status}
                </span>
              </div>

              <div className="space-y-2.5 pt-3 border-t border-white/10 text-xs">
                <div className="flex justify-between">
                  <span className="text-[#A8A5B8]">Population</span>
                  <span className="font-mono font-semibold text-white tabular-nums">
                    {selectedNode.area.population.toLocaleString()}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#A8A5B8]">Arrival Day</span>
                  <span className="font-mono font-semibold text-[#2563EB] tabular-nums">
                    Day {selectedNode.area.arrival_day}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#A8A5B8]">Peak Day</span>
                  <span className="font-mono font-semibold text-white tabular-nums">
                    Day {selectedNode.area.peak_day}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#A8A5B8]">Hospital Strain</span>
                  <span className="font-mono font-semibold text-[#F28B95] tabular-nums">
                    {selectedNode.area.hospital_strain_day ? `Day ${selectedNode.area.hospital_strain_day}` : '—'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#A8A5B8]">Attack Rate</span>
                  <span className="font-mono font-semibold text-[#DBEAFE] tabular-nums">
                    {(selectedNode.area.attack_rate * 100).toFixed(1)}%
                  </span>
                </div>
              </div>
            </div>
          ) : (
            <div className="text-xs text-[#A8A5B8]">Select a sector column to inspect its telemetry.</div>
          )}

          {/* Timeline Scrubber */}
          <div className="pt-4 border-t border-white/10 space-y-2.5">
            <div className="flex items-center justify-between text-[11px] font-mono text-[#A8A5B8]">
              <span>Timeline Scrubber</span>
              <span className="font-semibold text-[#DBEAFE]">Day {selectedDay}</span>
            </div>
            <input
              type="range"
              min={0}
              max={maxDay}
              value={selectedDay}
              onChange={(e) => {
                setPlaying(false);
                setSelectedDay(Number(e.target.value));
              }}
              className="w-full accent-[#DBEAFE] cursor-pointer"
              aria-label="Spatial diorama day scrubber"
            />
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  if (selectedDay >= maxDay) setSelectedDay(0);
                  setPlaying(!playing);
                }}
                className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-full bg-[#DBEAFE] hover:bg-[#BCE486] text-[#0F172A] text-xs font-semibold transition-colors"
              >
                {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                <span>{playing ? 'Pause' : 'Play Wave'}</span>
              </button>
              <button
                onClick={() => {
                  setPlaying(false);
                  setSelectedDay(0);
                }}
                className="p-1.5 rounded-full border border-white/15 bg-white/5 text-[#94A3B8] hover:text-white"
                title="Reset to Day 0"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
