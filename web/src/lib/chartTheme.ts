/**
 * Scientific ECharts design system (Kiko Pastor–inspired restraint)
 * Graphite axes, subtle lavender-grey gridlines, Periwinkle primary series,
 * restrained Lime secondary highlights, and crisp floating tooltips.
 */
export const CHART_PALETTE = {
  ink: '#0F0F0F',
  muted: '#5C596B',
  grid: '#EAE7F2',
  periwinkle: '#6E6FF5',
  lime: '#7EB31E',
  limeFill: '#BEF54D',
  success: '#1E7A60',
  warning: '#B87914',
  danger: '#C24150',
  lavender: '#D0CDDB',
};

export const BASE_TOOLTIP = {
  trigger: 'axis',
  backgroundColor: 'rgba(255, 255, 255, 0.96)',
  borderColor: '#E2DFEC',
  borderWidth: 1,
  padding: [10, 12],
  textStyle: {
    color: '#0F0F0F',
    fontSize: 12,
    fontFamily: '"Lufga", "Plus Jakarta Sans", sans-serif',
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
    color: '#5C596B',
    fontSize: 11,
    fontFamily: '"Lufga", "Plus Jakarta Sans", sans-serif',
  },
};

export const BASE_X_AXIS = {
  axisLine: { lineStyle: { color: '#DCD8E8' } },
  axisTick: { show: false },
  axisLabel: {
    color: '#5C596B',
    fontSize: 10,
    fontFamily: '"IBM Plex Mono", monospace',
  },
  splitLine: { show: false },
};

export const BASE_Y_AXIS = {
  axisLine: { show: false },
  axisTick: { show: false },
  nameTextStyle: {
    color: '#5C596B',
    fontSize: 10,
    fontFamily: '"Lufga", "Plus Jakarta Sans", sans-serif',
  },
  axisLabel: {
    color: '#5C596B',
    fontSize: 10,
    fontFamily: '"IBM Plex Mono", monospace',
  },
  splitLine: { lineStyle: { color: '#EAE7F2', type: 'dashed' as const } },
};
