import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { Activity, ArrowUpRight, Globe2, Orbit } from 'lucide-react';
import StarBorder from '../components/react-bits/StarBorder';
import { EpiSwarmBrand } from '../components/ui/EpiSwarmBrand';
import './Landing.css';

function EpidemicGlobe() {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;

    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    let rafId = 0;
    let angleOffset = -0.28;

    const draw = () => {
      const width = element.clientWidth || 440;
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      if (element.width !== Math.round(width * ratio)) {
        element.width = element.height = Math.round(width * ratio);
      }
      const ctx = element.getContext('2d');
      if (!ctx) return;

      ctx.save();
      ctx.clearRect(0, 0, element.width, element.height);
      ctx.scale(ratio, ratio);
      const cx = width / 2;
      const cy = width / 2;
      const radius = width * 0.42;

      // Ambient outer atmospheric halo
      const halo = ctx.createRadialGradient(cx, cy, radius * 0.55, cx, cy, radius * 1.18);
      halo.addColorStop(0, 'rgba(130, 195, 235, 0.24)');
      halo.addColorStop(0.7, 'rgba(56, 118, 168, 0.08)');
      halo.addColorStop(1, 'rgba(20, 48, 76, 0)');
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, radius * 1.18, 0, Math.PI * 2);
      ctx.fill();

      // Glossy 3D sphere base shading (matches Reference 1 dimensional ceramic/glass object)
      const sphereGrad = ctx.createRadialGradient(
        cx - radius * 0.34,
        cy - radius * 0.36,
        radius * 0.08,
        cx + radius * 0.12,
        cy + radius * 0.18,
        radius * 1.05
      );
      sphereGrad.addColorStop(0, '#F1F6FA');
      sphereGrad.addColorStop(0.28, '#D5E2EC');
      sphereGrad.addColorStop(0.68, '#7A99B4');
      sphereGrad.addColorStop(0.92, '#345778');
      sphereGrad.addColorStop(1, '#1E3B56');

      ctx.fillStyle = sphereGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx.fill();

      // Clip interior for latitude/longitude arcs and propagation network
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx.clip();

      // Fine architectural latitude/longitude curves
      ctx.strokeStyle = 'rgba(25, 58, 86, 0.18)';
      ctx.lineWidth = 1;
      for (let lat = -2; lat <= 2; lat++) {
        const yOff = (lat / 3) * radius * 0.85;
        const rLat = Math.sqrt(Math.max(0, radius * radius - yOff * yOff));
        ctx.beginPath();
        ctx.ellipse(cx, cy + yOff, rLat, rLat * 0.24, 0, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Fibonacci population nodes & propagation links
      const nodes: Array<{ x: number; y: number; z: number; active: boolean }> = [];
      const N = 260;
      for (let i = 0; i < N; i++) {
        const y = 1 - (2 * (i + 0.5)) / N;
        const phi = i * Math.PI * (3 - Math.sqrt(5)) + angleOffset;
        const ring = Math.sqrt(1 - y * y);
        const x = Math.cos(phi) * ring;
        const z = Math.sin(phi) * ring;
        if (z > -0.05) {
          const contour = Math.sin(5 * x + 2 * y) + Math.cos(4 * z - 3 * y);
          nodes.push({
            x: cx + x * radius * 0.94,
            y: cy + y * radius * 0.94,
            z,
            active: contour > 0.85,
          });
        }
      }

      // Draw network edges between nearby active nodes
      ctx.lineWidth = 0.85;
      for (let i = 0; i < nodes.length; i++) {
        if (!nodes[i].active) continue;
        for (let j = i + 1; j < nodes.length; j++) {
          if (!nodes[j].active) continue;
          const dx = nodes[i].x - nodes[j].x;
          const dy = nodes[i].y - nodes[j].y;
          const dist = Math.hypot(dx, dy);
          if (dist < radius * 0.42) {
            ctx.strokeStyle = `rgba(37, 99, 235, ${0.14 + 0.25 * Math.min(nodes[i].z, nodes[j].z)})`;
            ctx.beginPath();
            ctx.moveTo(nodes[i].x, nodes[i].y);
            ctx.lineTo(nodes[j].x, nodes[j].y);
            ctx.stroke();
          }
        }
      }

      // Draw nodes
      for (const n of nodes) {
        const alpha = Math.max(0.12, Math.min(0.95, 0.25 + 0.7 * n.z));
        ctx.fillStyle = n.active
          ? `rgba(204, 243, 129, ${alpha})`
          : `rgba(30, 64, 102, ${alpha * 0.42})`;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.active ? 2.6 + n.z * 1.8 : 1.1 + n.z * 0.7, 0, Math.PI * 2);
        ctx.fill();
      }

      // Specular rim highlight
      const rim = ctx.createLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius);
      rim.addColorStop(0, 'rgba(255, 255, 255, 0.42)');
      rim.addColorStop(0.35, 'rgba(255, 255, 255, 0)');
      rim.addColorStop(1, 'rgba(15, 35, 55, 0.32)');
      ctx.strokeStyle = rim;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(cx, cy, radius - 1.5, 0, Math.PI * 2);
      ctx.stroke();

      ctx.restore();
      ctx.restore();
    };

    const tick = () => {
      angleOffset += 0.0022;
      draw();
      if (!reducedMotion) {
        rafId = requestAnimationFrame(tick);
      }
    };

    const observer = new ResizeObserver(draw);
    observer.observe(element);
    draw();
    if (!reducedMotion) {
      rafId = requestAnimationFrame(tick);
    }
    return () => {
      observer.disconnect();
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, []);

  return <canvas ref={canvas} className="landing-sphere" aria-hidden="true" />;
}

export default function Landing() {
  return (
    <div className="landing-outer">
      <main className="landing-frame">
        {/* Top Bar matching Reference 1 */}
        <header className="landing-header">
          <EpiSwarmBrand variant="dark" />

          <nav aria-label="Landing Navigation" className="landing-nav">
            <Link to="/" className="is-active">Overview</Link>
            <Link to="/case-file">Builder</Link>
            <Link to="/simulate">Simulate</Link>
            <Link to="/insights">Insights</Link>
            <Link to="/agents">Agents</Link>
            <Link to="/insights?tab=calibration">Evidence</Link>
          </nav>

          <Link to="/case-file" className="landing-top-cta">
            Open Studio
          </Link>
        </header>

        {/* Centerpiece Hero Composition: unified 3-column EPI [Globe] SWARM lockup */}
        <section className="landing-hero">
          <div className="landing-lockup">
            <h1 className="landing-lockup-grid" aria-label="EpiSwarm">
              <span className="landing-wordmark-text landing-word-left">EPI</span>
              <span className="landing-centerpiece">
                <EpidemicGlobe />
                <span className="landing-cta-wrap">
                  <StarBorder
                    as={Link}
                    to="/case-file"
                    backgroundColor="#CCF381"
                    textColor="#142A3C"
                    radius={9999}
                    color="#ffffff"
                    sparkle={false}
                    className="landing-lime-cta"
                  >
                    Explore Scenarios <ArrowUpRight size={16} aria-hidden="true" />
                  </StarBorder>
                </span>
              </span>
              <span className="landing-wordmark-text landing-word-right">SWARM</span>
            </h1>
          </div>

          <div className="landing-subrow" aria-hidden="true">
            <div className="landing-sub-left">
              <span>Agent-based epidemic simulation · Configurable regions &amp; diseases.</span>
              <span className="landing-hairline" />
            </div>
            <div className="landing-sub-right">
              <span className="landing-hairline" />
              <span>Status</span>
              <Activity size={13} className="text-[#CCF381]" aria-hidden="true" />
              <span>UNCALIBRATED</span>
            </div>
          </div>

          {/* Right mid-height callout matching Reference 1 */}
          <aside className="landing-right-callout">
            <p>
              Greater London reference pack
              <br />
              33 verified borough areas
            </p>
            <div className="landing-stem" aria-hidden="true">
              <span className="landing-dot" />
            </div>
            <div className="landing-mini-globe" aria-hidden="true">
              <Globe2 size={24} className="text-[#7DD3FC]" />
            </div>
            <Link to="/insights?tab=calibration" className="landing-learn-link">
              Learn More
            </Link>
          </aside>
        </section>

        {/* Bottom 3-column floating strip matching Reference 1 */}
        <footer className="landing-footer">
          <div className="landing-footer-left">
            <div className="landing-cohort-dots">
              <div className="landing-avatars" aria-hidden="true">
                <span style={{ background: '#93C5FD' }} />
                <span style={{ background: '#CCF381' }} />
                <span style={{ background: '#38BDF8' }} />
                <span style={{ background: '#E2E8F0' }} />
              </div>
              <span className="landing-cohort-label">Featured Demo: 50k Agents</span>
            </div>
            <div className="landing-stem-sm" aria-hidden="true">
              <span className="landing-dot" />
            </div>
            <div className="landing-pill-note">
              Gemini-driven behavioural decisions (when enabled).
            </div>
          </div>

          <div className="landing-highlight-card">
            <div className="landing-highlight-thumb" aria-hidden="true">
              <Orbit size={28} className="text-[#7DD3FC]" />
              <span>London Pack</span>
            </div>
            <div className="landing-highlight-metrics">
              <div className="landing-highlight-big tabular-nums">50,000</div>
              <div className="landing-highlight-sub">Synthetic Agents (Featured Demo)</div>
              <div className="landing-highlight-meta">
                <span>Greater London</span>
                <span className="landing-highlight-div" />
                <span>
                  9,002,488
                  <br />
                  SOURCE-REGION POP.
                </span>
              </div>
            </div>
          </div>

          <div className="landing-footer-right">
            <Link to="/simulate" className="landing-secondary-link">
              Simulation Control Center <ArrowUpRight size={14} aria-hidden="true" />
            </Link>
          </div>
        </footer>
      </main>
    </div>
  );
}
