import React, { useEffect, useMemo, useRef, useState } from 'react';
import { LiveDayFrame } from '../api/types';

type SampledAgent = NonNullable<LiveDayFrame['sampled_agents']>[number];

interface SampledAgentsCanvasProps {
  agents: SampledAgent[];
  areaNameMap?: Map<string, string>;
  reducedMotion?: boolean;
  onSelectAgent: (agentId: number) => void;
}

function stateColor(state: string): string {
  if (state.startsWith('I')) return '#D65C68';
  if (state === 'E') return '#D69A35';
  if (state === 'R') return '#25866C';
  if (state === 'D') return '#172923';
  return '#508675';
}

export const SampledAgentsCanvas: React.FC<SampledAgentsCanvasProps> = ({
  agents,
  areaNameMap,
  reducedMotion = false,
  onSelectAgent,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hovered, setHovered] = useState<{ agent: SampledAgent; x: number; y: number } | null>(null);

  const counts = useMemo(() => {
    let s = 0,
      e = 0,
      i = 0,
      r = 0,
      d = 0;
    for (const ag of agents) {
      if (ag.state.startsWith('I')) i++;
      else if (ag.state === 'E') e++;
      else if (ag.state === 'R') r++;
      else if (ag.state === 'D') d++;
      else s++;
    }
    return { s, e, i, r, d };
  }, [agents]);

  // Group agents deterministically by home_area into a clean spatial node matrix
  const layout = useMemo(() => {
    const sorted = [...agents].sort((a, b) => {
      const areaCmp = a.home_area.localeCompare(b.home_area);
      return areaCmp !== 0 ? areaCmp : a.id - b.id;
    });
    const width = 460;
    const height = 220;
    const n = Math.max(1, sorted.length);
    const padX = 16;
    const padY = 16;
    const availW = width - padX * 2;
    const availH = height - padY * 2;
    const cols = Math.max(10, Math.ceil(Math.sqrt((n * availW) / availH)));
    const rows = Math.max(1, Math.ceil(n / cols));
    const cellW = availW / cols;
    const cellH = availH / rows;
    const radius = Math.max(2.6, Math.min(5.2, Math.floor(Math.min(cellW, cellH) * 0.34)));

    const cells = sorted.map((agent, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const x = padX + col * cellW + cellW / 2;
      const y = padY + row * cellH + cellH / 2;
      return { agent, x, y, radius };
    });

    return { width, height, cells };
  }, [agents]);

  useEffect(() => {
    if (reducedMotion) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1;
    canvas.width = layout.width * dpr;
    canvas.height = layout.height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Soft lavender-to-white scientific backdrop
    const grad = ctx.createLinearGradient(0, 0, layout.width, layout.height);
    grad.addColorStop(0, '#F7FAF7');
    grad.addColorStop(1, '#EAF0E9');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, layout.width, layout.height);

    // Subtle scientific coordinate rings
    ctx.strokeStyle = 'rgba(138, 139, 254, 0.18)';
    ctx.lineWidth = 1;
    for (const r of [55, 105, 155]) {
      ctx.beginPath();
      ctx.arc(layout.width / 2, layout.height / 2, r, 0, Math.PI * 2);
      ctx.stroke();
    }

    for (const cell of layout.cells) {
      const color = stateColor(cell.agent.state);
      const isInf = cell.agent.state.startsWith('I');
      const isExp = cell.agent.state === 'E';

      // Outer transmission halo for infectious / exposed agents
      if (isInf || isExp) {
        ctx.fillStyle = isInf ? 'rgba(214, 92, 104, 0.22)' : 'rgba(214, 154, 53, 0.2)';
        ctx.beginPath();
        ctx.arc(cell.x, cell.y, cell.radius + 2.8, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.fillStyle = color;
      ctx.globalAlpha = cell.agent.state === 'S' ? 0.65 : 0.96;
      ctx.beginPath();
      ctx.arc(cell.x, cell.y, cell.radius, 0, Math.PI * 2);
      ctx.fill();
      ctx.globalAlpha = 1;
    }
  }, [layout, reducedMotion]);

  const findAgentAt = (clientX: number, clientY: number): { agent: SampledAgent; x: number; y: number } | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const scaleX = layout.width / Math.max(1, rect.width);
    const scaleY = layout.height / Math.max(1, rect.height);
    const px = (clientX - rect.left) * scaleX;
    const py = (clientY - rect.top) * scaleY;

    for (const cell of layout.cells) {
      const dx = px - cell.x;
      const dy = py - cell.y;
      if (dx * dx + dy * dy <= (cell.radius + 4) * (cell.radius + 4)) {
        return { agent: cell.agent, x: clientX - rect.left, y: clientY - rect.top };
      }
    }
    return null;
  };

  if (reducedMotion) {
    return (
      <div className="h-56 bg-[#12131B] rounded-2xl p-4 border border-white/10 flex flex-col justify-center items-center text-center">
        <p className="text-xs text-white font-semibold mb-2">Reduced Motion Active</p>
        <div className="flex flex-wrap justify-center gap-3 text-xs font-mono">
          <span className="text-[#508675]">S: {counts.s}</span>
          <span className="text-[#D69A35]">E: {counts.e}</span>
          <span className="text-[#D65C68]">I: {counts.i}</span>
          <span className="text-[#25866C]">R: {counts.r}</span>
          <span className="text-white">D: {counts.d}</span>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-2.5">
      <div className="h-56 rounded-2xl relative overflow-hidden border border-[#D4DFD7] bg-[#F7FAF7]">
        {agents.length === 0 ? (
          <div className="h-full flex items-center justify-center text-xs text-[#52675C] font-mono">
            Awaiting sampled agents…
          </div>
        ) : (
          <canvas
            ref={canvasRef}
            onMouseMove={(e) => setHovered(findAgentAt(e.clientX, e.clientY))}
            onMouseLeave={() => setHovered(null)}
            onClick={(e) => {
              const hit = findAgentAt(e.clientX, e.clientY);
              if (hit) onSelectAgent(hit.agent.id);
            }}
            className="w-full h-full cursor-pointer block"
          />
        )}
        {hovered && (
          <div
            className="pointer-events-none absolute z-20 px-2.5 py-1.5 rounded-xl bg-[#14151E]/85 backdrop-blur-sm border border-white/10 text-[10px] font-mono text-white shadow-lg whitespace-nowrap"
            style={{
              left: Math.min(200, Math.max(8, hovered.x + 10)),
              top: Math.max(8, hovered.y - 34),
            }}
          >
            <span className="font-semibold">#{hovered.agent.id}</span> ·{' '}
            {areaNameMap?.get(hovered.agent.home_area) || hovered.agent.home_area} &rarr;{' '}
            {areaNameMap?.get(hovered.agent.work_area) || hovered.agent.work_area}{' '}
            <span className="px-1.5 py-0.2 rounded-full bg-[#D0EF9F] text-[#172923] font-semibold">
              {hovered.agent.state}
            </span>
          </div>
        )}
      </div>

      {/* Live Compartment Pills */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#E9F2EC] text-[#172923] border border-[#D8D5EB]">
            <span className="w-2 h-2 rounded-full bg-[#508675]" />S {counts.s}
          </span>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#FFF6E5] text-[#9E6A12] border border-[#F2D59B]">
            <span className="w-2 h-2 rounded-full bg-[#D69A35]" />E {counts.e}
          </span>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#FDEEEF] text-[#C24150] border border-[#F2BCC1]">
            <span className="w-2 h-2 rounded-full bg-[#D65C68]" />I {counts.i}
          </span>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#ECF7F3] text-[#1E7A60] border border-[#BEE3D8]">
            <span className="w-2 h-2 rounded-full bg-[#25866C]" />R {counts.r}
          </span>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#EAF0E9] text-[#172923] border border-[#D4DFD7]">
            <span className="w-2 h-2 rounded-full bg-[#172923]" />D {counts.d}
          </span>
        </div>
        <span className="text-[#4A6056]">Click node to inspect</span>
      </div>
    </div>
  );
};
