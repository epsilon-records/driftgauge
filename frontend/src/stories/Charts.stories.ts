import type { Meta, StoryObj } from '@storybook/sveltekit';
import Timeline from '#lib/components/Timeline.svelte';

const dates = Array.from({ length: 28 }, (_, i) => `2026-03-${String(i + 1).padStart(2, '0')}`);
// Synthetic values with two missing days, so the gap is visible.
const values = dates.map((_, i) => (i === 9 || i === 10 ? null : 3 + Math.sin(i / 3) + (i > 21 ? 1 : 0)));

const meta = { title: 'Dashboard/Timeline', component: Timeline } satisfies Meta<typeof Timeline>;
export default meta;
type Story = StoryObj<typeof meta>;

export const MoodWithGaps: Story = {
	args: { title: 'Mood', unit: '1 to 5', dates, values, baseline: { median: 3, low: 2.2, high: 3.8 } }
};
export const StudyPhases: Story = {
	args: {
		title: 'Energy', dates, values,
		phases: [
			{ name: 'Baseline', start: '2026-03-01', end: '2026-03-14' },
			{ name: 'Observation', start: '2026-03-15', end: null }
		]
	}
};
