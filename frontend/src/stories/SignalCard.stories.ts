import type { Meta, StoryObj } from '@storybook/sveltekit';
import SignalCard from '#lib/components/SignalCard.svelte';
import { signal } from './fixtures';

const meta = { title: 'Dashboard/SignalCard', component: SignalCard } satisfies Meta<typeof SignalCard>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Confirmed: Story = { args: { signal: signal(), open: true } };
export const Unconfirmed: Story = { args: { signal: signal({ persistent: false }) } };
export const Usual: Story = { args: { signal: signal({ flagged: false, persistent: false, direction: 'usual' }) } };
export const NotEnoughData: Story = {
	args: { signal: signal({ status: 'insufficient_data', flagged: false, persistent: false, direction: null }) }
};
