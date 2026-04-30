import { describe, it, expect } from 'vitest';
import { formatNumber, formatCellValue } from '../../../src/utils/number-format';

describe('formatNumber', () => {
  it('formats integers without decimal places', () => {
    expect(formatNumber(42153)).toMatch(/42[,.]?153/);
  });

  it('formats floats with up to 2 decimal places', () => {
    const result = formatNumber(3.14159);
    expect(result).toContain('3.14');
  });

  it('handles zero', () => {
    expect(formatNumber(0)).toBe('0');
  });

  it('handles negative numbers', () => {
    const result = formatNumber(-1234);
    expect(result).toContain('1,234');
  });

  it('formats compact notation', () => {
    const result = formatNumber(1_234_567, true);
    expect(result).toMatch(/1[.,]2M/i);
  });

  it('handles Infinity', () => {
    expect(formatNumber(Infinity)).toBe('Infinity');
  });

  it('handles NaN via isFinite guard', () => {
    expect(formatNumber(NaN)).toBe('NaN');
  });
});

describe('formatCellValue', () => {
  it('returns empty string for null', () => {
    expect(formatCellValue(null, 'string')).toBe('');
  });

  it('returns empty string for undefined', () => {
    expect(formatCellValue(undefined, 'string')).toBe('');
  });

  it('formats number type', () => {
    const result = formatCellValue(42000, 'number');
    expect(result).toMatch(/42[,.]?000/);
  });

  it('formats integer type', () => {
    const result = formatCellValue(99, 'integer');
    expect(result).toBe('99');
  });

  it('formats boolean true', () => {
    expect(formatCellValue(true, 'boolean')).toBe('true');
  });

  it('formats boolean false', () => {
    expect(formatCellValue(false, 'boolean')).toBe('false');
  });

  it('returns string as-is', () => {
    expect(formatCellValue('hello world', 'string')).toBe('hello world');
  });

  it('converts non-string non-number to string', () => {
    expect(formatCellValue('2024-01-15', 'date')).toBe('2024-01-15');
  });
});
