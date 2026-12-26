import type { Signal } from '#lib/api';

/** Synthetic signal, as the API would return it. */
export function signal(over: Partial<Signal> = {}): Signal {
	return {
		key: 'late_night',
		label: 'Late-night posting',
		unit: 'share of posts',
		source: 'activity',
		measures: 'The share of your posts made between midnight and 5am.',
		alternatives: ['Travel or a change of time zone', 'A deadline or shift work'],
		status: 'assessed',
		summary: 'Higher than your usual over the last 7 days.',
		confidence: 'Seen on two days in a row; could still be chance.',
		direction: 'higher',
		flagged: true,
		persistent: true,
		effect: 2.4,
		recent_median: 0.4,
		baseline_median: 0.1,
		...over
	};
}
