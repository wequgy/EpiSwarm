/** Shared visual defaults for scientific charts. */
export const CHART_PALETTE = {
  ink: '#0F172A',
  muted: '#64748B',
  grid: '#E2E8F0',
  periwinkle: '#2563EB',
  lime: '#1D4ED8',
  limeFill: '#DBEAFE',
  success: '#10B981',
  warning: '#F59E0B',
  danger: '#E11D48',
  lavender: '#94A3B8',
};

export const BASE_TOOLTIP = {
  trigger: 'axis',
  backgroundColor: 'rgba(255, 255, 255, 0.96)',
  borderColor: '#E2E8F0',
  borderWidth: 1,
  padding: [10, 12],
  textStyle: {
    color: '#0F172A',
    fontSize: 12,
    fontFamily: '"Instrument Sans", sans-serif',
  },
  extraCssText: 'box-shadow: 0 12px 30px -10px rgba(15, 23, 42, 0.12); border-radius: 12px;',
};

export const BASE_LEGEND = {
  top: 0,
  right: 0,
  icon: 'circle',
  itemWidth: 8,
  itemHeight: 8,
  itemGap: 14,
  textStyle: {
    color: '#64748B',
    fontSize: 11,
    fontFamily: '"Instrument Sans", sans-serif',
  },
};

export const BASE_X_AXIS = {
  axisLine: { lineStyle: { color: '#E2E8F0' } },
  axisTick: { show: false },
  axisLabel: {
    color: '#64748B',
    fontSize: 10,
    fontFamily: '"IBM Plex Mono", monospace',
  },
  splitLine: { show: false },
};

export const BASE_Y_AXIS = {
  axisLine: { show: false },
  axisTick: { show: false },
  nameTextStyle: {
    color: '#64748B',
    fontSize: 10,
    fontFamily: '"Instrument Sans", sans-serif',
  },
  axisLabel: {
    color: '#4A6056',
    fontSize: 10,
    fontFamily: '"IBM Plex Mono", monospace',
  },
  splitLine: { lineStyle: { color: '#E3EBE4', type: 'dashed' as const } },
};
