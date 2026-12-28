import { describe, expect, it } from 'vitest';
import { addDays, LEVELS, number, shortDate, toList, wordCount } from '#lib/format';

describe('format helpers', () => {
	it('formats dates without shifting them across time zones', () => {
		expect(shortDate('2026-03-01')).toBe('1 Mar');
		expect(addDays('2026-02-27', 3)).toBe('2026-03-02');
		expect(addDays('2026-01-01', -1)).toBe('2025-12-31');
	});

	it('shows a dash for a missing number rather than a zero', () => {
		expect(number(null)).toBe('–');
		expect(number(undefined)).toBe('–');
		expect(number(0)).toBe('0.0');
		expect(number(1.26, 1)).toBe('1.3');
	});

	it('splits lists and counts words', () => {
		expect(toList('peanuts, \n shellfish,,')).toEqual(['peanuts', 'shellfish']);
		expect(wordCount('  one two\nthree ')).toBe(3);
		expect(wordCount('   ')).toBe(0);
	});

	it('never words a level as a diagnosis', () => {
		for (const level of Object.values(LEVELS)) {
			expect(level.title).not.toMatch(/mania|depress|episode|disorder|diagnos/i);
		}
	});
});
