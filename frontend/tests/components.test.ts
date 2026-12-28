import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import DriftDial from '#lib/components/DriftDial.svelte';
import Heatmap from '#lib/components/Heatmap.svelte';
import SignalCard from '#lib/components/SignalCard.svelte';
import Timeline from '#lib/components/Timeline.svelte';
import { signal } from './fixtures';

describe('DriftDial', () => {
	it('says there is not enough data instead of showing a number', () => {
		render(DriftDial, { index: null, level: 'not_enough_data' });
		expect(screen.getByRole('img')).toHaveAccessibleName('Drift index: not enough data yet');
	});

	it('reads out the index together with its plausible range', () => {
		render(DriftDial, { index: 62, low: 48, high: 74, level: 'notable_shift' });
		const name = screen.getByRole('img').getAttribute('aria-label') ?? '';
		expect(name).toContain('62 of 100');
		expect(name).toContain('48 to 74');
	});
});

describe('SignalCard', () => {
	it('explains a confirmed signal and lists other explanations', () => {
		render(SignalCard, { signal: signal(), open: true });
		expect(screen.getByText('Higher than usual')).toBeInTheDocument();
		expect(screen.getByText('Travel or a change of time zone')).toBeInTheDocument();
		expect(screen.getByText(/could still be chance/)).toBeInTheDocument();
	});

	it('marks an unconfirmed change as only possible', () => {
		render(SignalCard, { signal: signal({ persistent: false }) });
		expect(screen.getByText('Possible change, not yet confirmed')).toBeInTheDocument();
	});

	it('does not judge a signal that lacks data', () => {
		render(SignalCard, {
			signal: signal({ status: 'insufficient_data', flagged: false, persistent: false, direction: null })
		});
		expect(screen.getByText('Not enough data')).toBeInTheDocument();
	});
});

describe('charts', () => {
	it('draws a timeline with gaps and a heatmap without errors', () => {
		const { container } = render(Timeline, {
			title: 'Mood',
			dates: ['2026-03-01', '2026-03-02', '2026-03-03', '2026-03-04'],
			values: [3, null, 4, 2],
			baseline: { median: 3, low: 2, high: 4 }
		});
		expect(container.querySelector('svg')).not.toBeNull();
		expect(container.textContent).toMatch(/1/);
		const heat = render(Heatmap, {
			title: 'Recent',
			cells: Array.from({ length: 7 }, (_, d) => Array.from({ length: 24 }, (_, h) => (d + h) % 3))
		});
		expect(heat.container.querySelectorAll('rect')).toHaveLength(7 * 24);
	});
});
