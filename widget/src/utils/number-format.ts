const intFormatter = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 });
const floatFormatter = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const compactFormatter = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 });

export function formatNumber(value: number, compact = false): string {
  if (!isFinite(value)) return String(value);
  if (compact) return compactFormatter.format(value);
  if (Number.isInteger(value)) return intFormatter.format(value);
  return floatFormatter.format(value);
}

export function formatCellValue(value: unknown, type: string): string {
  if (value === null || value === undefined) return '';
  if (type === 'number' || type === 'integer') {
    const n = Number(value);
    if (isNaN(n)) return String(value);
    return formatNumber(n);
  }
  if (type === 'boolean') return value ? 'true' : 'false';
  return String(value);
}
