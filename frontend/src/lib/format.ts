export const LEVELS: Record<string, { title: string; tone: 'calm' | 'watch' | 'shift' | 'none' }> = {
	not_enough_data: { title: 'Not enough data yet', tone: 'none' },
	usual: { title: 'Within your usual range', tone: 'calm' },
	some_movement: { title: 'Some movement', tone: 'watch' },
	notable_shift: { title: 'Notable shift from your usual', tone: 'shift' }
};

export function shortDate(iso: string): string {
	const [y, m, d] = iso.split('-').map(Number);
	return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', {
		day: 'numeric',
		month: 'short',
		timeZone: 'UTC'
	});
}

export function addDays(iso: string, days: number): string {
	const [y, m, d] = iso.split('-').map(Number);
	return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

export function number(value: number | null | undefined, digits = 1): string {
	return value === null || value === undefined ? '–' : value.toFixed(digits);
}

/** Comma or newline separated text to a clean list. */
export function toList(text: string): string[] {
	return text
		.split(/[\n,]/)
		.map((s) => s.trim())
		.filter(Boolean);
}

export function wordCount(text: string): number {
	return text.trim() ? text.trim().split(/\s+/).length : 0;
}
