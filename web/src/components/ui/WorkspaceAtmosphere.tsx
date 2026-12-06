import React from 'react';
import { GridPattern } from '../magicui/grid-pattern';
import { DotPattern } from '../magicui/dot-pattern';

export type WorkspaceTone = 'case-file' | 'simulate' | 'insights' | 'agents' | 'settings';
export type TransitionVariant = 'atmospheric' | 'clean';

interface WorkspaceAtmosphereProps {
  tone: WorkspaceTone;
  variant?: TransitionVariant;
}

/**
 * Reversible atmospheric blue-to-light transition and subtle Magic UI spatial
 * grid / dot-pattern backdrop seated beneath the global TopBar.
 *
 * Variant A ("clean"): Flat light workspace background directly under the navbar.
 * Variant B ("atmospheric"): Soft blue-to-ice vertical gradient + route-tuned
 * spatial grid and restrained dot matrix that fades cleanly into the light body.
 */
export const WorkspaceAtmosphere: React.FC<WorkspaceAtmosphereProps> = ({
  tone,
  variant = 'atmospheric',
}) => {
  if (variant === 'clean') return null;

  const isSimulate = tone === 'simulate';
  const isAgents = tone === 'agents';
  const isSettings = tone === 'settings';
  const isInsights = tone === 'insights';

  return (
    <div
      data-atmosphere="true"
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 top-0 h-[340px] overflow-hidden z-0"
    >
      {/* Subtle atmospheric ocean-blue-to-light fade from navbar */}
      <div
        className="absolute inset-0"
        style={{
          background: isSimulate
            ? 'linear-gradient(180deg, rgba(38, 72, 103, 0.14) 0%, rgba(191, 214, 234, 0.24) 130px, rgba(244, 247, 251, 0) 340px)'
            : isSettings
              ? 'linear-gradient(180deg, rgba(38, 72, 103, 0.065) 0%, rgba(216, 227, 238, 0.15) 110px, rgba(244, 247, 251, 0) 280px)'
              : 'linear-gradient(180deg, rgba(38, 72, 103, 0.105) 0%, rgba(210, 225, 240, 0.20) 120px, rgba(244, 247, 251, 0) 320px)',
        }}
      />

      {/* Magic UI GridPattern echoing the Landing Page 96px spatial grid */}
      <GridPattern
        width={64}
        height={64}
        squares={
          isSimulate
            ? [
                [2, 1],
                [5, 0],
                [9, 1],
                [14, 0],
              ]
            : tone === 'case-file'
              ? [
                  [3, 1],
                  [11, 0],
                ]
              : undefined
        }
        className={
          isSettings
            ? 'stroke-[#264867]/[0.04] fill-[#264867]/[0.015] [mask-image:linear-gradient(to_bottom,white_0%,transparent_72%)]'
            : isInsights
              ? 'stroke-[#264867]/[0.055] fill-[#264867]/[0.02] [mask-image:linear-gradient(to_bottom,white_0%,transparent_80%)]'
              : 'stroke-[#264867]/[0.075] fill-[#264867]/[0.025] [mask-image:linear-gradient(to_bottom,white_0%,transparent_88%)]'
        }
      />

      {/* Magic UI DotPattern accent for Simulation telemetry & Agents census */}
      {(isSimulate || isAgents) && (
        <DotPattern
          width={22}
          height={22}
          cr={1}
          className={
            isSimulate
              ? 'fill-[#2563EB]/20 [mask-image:radial-gradient(620px_220px_at_82%_18%,white,transparent)]'
              : 'fill-[#264867]/15 [mask-image:radial-gradient(560px_200px_at_22%_16%,white,transparent)]'
          }
        />
      )}
    </div>
  );
};
