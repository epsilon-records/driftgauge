import type { Meta, StoryObj } from '@storybook/sveltekit';
import DriftDial from '#lib/components/DriftDial.svelte';

const meta = { title: 'Dashboard/DriftDial', component: DriftDial } satisfies Meta<typeof DriftDial>;
export default meta;
type Story = StoryObj<typeof meta>;

export const NotEnoughData: Story = { args: { index: null, level: 'not_enough_data', assessed: 1, total: 12 } };
export const Usual: Story = { args: { index: 12, low: 5, high: 21, level: 'usual', assessed: 11, total: 12 } };
export const SomeMovement: Story = { args: { index: 38, low: 26, high: 49, level: 'some_movement', assessed: 10, total: 12 } };
export const NotableShift: Story = { args: { index: 66, low: 52, high: 78, level: 'notable_shift', assessed: 12, total: 12 } };
