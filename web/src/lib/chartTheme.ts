/** Shared visual defaults for scientific charts. */
export const CHART_PALETTE = {
  ink: '#172923',
  muted: '#4A6056',
  grid: '#E3EBE4',
  periwinkle: '#146C54',
  lime: '#52792C',
  limeFill: '#D0EF9F',
  success: '#1E7A60',
  warning: '#B87914',
  danger: '#C24150',
  lavender: '#C1D5C9',
};

export const BASE_TOOLTIP = {
  trigger: 'axis',
  backgroundColor: 'rgba(255, 255, 255, 0.96)',
  borderColor: '#D4DFD7',
  borderWidth: 1,
  padding: [10, 12],
  textStyle: {
    color: '#172923',
    fontSize: 12,
    fontFamily: '"Instrument Sans", sans-serif',
  },
  extraCssText: 'box-shadow: 0 12px 30px -10px rgba(15, 15, 15, 0.14); border-radius: 12px;',
};

export const BASE_LEGEND = {
  top: 0,
  right: 0,
  icon: 'circle',
  itemWidth: 8,
  itemHeight: 8,
  itemGap: 14,
  textStyle: {
    color: '#4A6056',
    fontSize: 11,
    fontFamily: '"Instrument Sans", sans-serif',
  },
};

export const BASE_X_AXIS = {
  axisLine: { lineStyle: { color: '#D4DFD7' } },
  axisTick: { show: false },
  axisLabel: {
    color: '#4A6056',
    fontSize: 10,
    fontFamily: '"IBM Plex Mono", monospace',
  },
  splitLine: { show: false },
};

export const BASE_Y_AXIS = {
  axisLine: { show: false },
  axisTick: { show: false },
  nameTextStyle: {
    color: '#4A6056',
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
