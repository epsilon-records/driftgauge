import { describe, expect, it } from 'vitest';
import { extent, gapPath, gaugeArc, gaugePoint, missingCount, scale } from '#lib/chart';

describe('chart helpers', () => {
	it('maps a domain onto a range, and survives a flat domain', () => {
		expect(scale([0, 10], [0, 100])(5)).toBe(50);
		expect(scale([3, 3], [0, 100])(3)).toBe(0);
	});

	it('ignores missing days when finding the extent', () => {
		const [low, high] = extent([null, 2, 4, null]);
		expect(low).toBeLessThan(2);
		expect(high).toBeGreaterThan(4);
		expect(extent([null, null])).toEqual([0, 1]);
	});

	it('breaks the line at a missing day instead of joining across it', () => {
		const path = gapPath([1, 2, null, 4], (i) => i, (v) => v);
		expect(path.match(/M/g)).toHaveLength(2);
		expect(path.match(/L/g)).toHaveLength(1);
		expect(missingCount([1, null, null])).toBe(2);
	});

	it('places the gauge ends on the left and right and clamps out-of-range values', () => {
		expect(gaugePoint(0, 100, 100, 50)[0]).toBeCloseTo(50);
		expect(gaugePoint(100, 100, 100, 50)[0]).toBeCloseTo(150);
		expect(gaugePoint(250, 100, 100, 50)).toEqual(gaugePoint(100, 100, 100, 50));
		expect(gaugeArc(0, 100, 100, 100, 50)).toMatch(/^M50\.0,100\.0A50,50/);
	});
});
