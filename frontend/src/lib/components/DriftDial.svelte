<script lang="ts">
	import { gaugeArc, gaugePoint } from '#lib/chart';
	import { LEVELS } from '#lib/format';

	type Props = {
		index: number | null;
		low?: number | null;
		high?: number | null;
		level: string;
		assessed?: number;
		total?: number;
	};
	let { index, low = null, high = null, level, assessed = 0, total = 0 }: Props = $props();

	const info = $derived(LEVELS[level] ?? LEVELS.not_enough_data);
	const needle = $derived(index === null ? null : gaugePoint(index, 100, 100, 62));
	const label = $derived(
		index === null
			? 'Drift index: not enough data yet'
			: `Drift index ${index} of 100, plausible range ${low} to ${high}. ${info.title}.`
	);
</script>

<figure class="dial tone-{info.tone}">
	<svg viewBox="0 0 200 118" role="img" aria-label={label}>
		<path d={gaugeArc(0, 100, 100, 100, 80)} class="track" />
		{#if index !== null && low !== null && high !== null}
			<path d={gaugeArc(low, high, 100, 100, 80)} class="range" />
			<path d={gaugeArc(0, index, 100, 100, 80)} class="value" />
			{#if needle}
				<line x1="100" y1="100" x2={needle[0]} y2={needle[1]} class="needle" />
				<circle cx="100" cy="100" r="4" class="hub" />
			{/if}
			<text x="100" y="88" class="number">{index}</text>
		{:else}
			<text x="100" y="88" class="number none">–</text>
		{/if}
		<text x="20" y="114" class="tick">0</text>
		<text x="180" y="114" class="tick">100</text>
	</svg>
	<figcaption>
		<strong>{info.title}</strong>
		{#if index !== null}
			<span>Plausible range {low} to {high} · {assessed} of {total} signals had enough data</span>
		{:else}
			<span>{assessed} of {total} signals have enough data. At least 3 are needed.</span>
		{/if}
	</figcaption>
</figure>

<style>
	.dial {
		margin: 0;
		text-align: center;
	}
	svg {
		width: 100%;
		max-width: 20rem;
	}
	path {
		fill: none;
		stroke-linecap: round;
	}
	.track {
		stroke: var(--line);
		stroke-width: 14;
	}
	.range {
		stroke: var(--tone-soft);
		stroke-width: 14;
	}
	.value {
		stroke: var(--tone);
		stroke-width: 6;
	}
	.needle {
		stroke: var(--ink);
		stroke-width: 2;
	}
	.hub {
		fill: var(--ink);
	}
	.number {
		font-size: 30px;
		font-weight: 650;
		text-anchor: middle;
		fill: var(--ink);
	}
	.none {
		fill: var(--muted);
	}
	.tick {
		font-size: 9px;
		text-anchor: middle;
		fill: var(--muted);
	}
	figcaption {
		display: grid;
		gap: 0.25rem;
	}
	figcaption span {
		color: var(--muted);
		font-size: 0.85rem;
	}
	.tone-calm {
		--tone: var(--calm);
		--tone-soft: var(--calm-soft);
	}
	.tone-watch {
		--tone: var(--watch);
		--tone-soft: var(--watch-soft);
	}
	.tone-shift {
		--tone: var(--shift);
		--tone-soft: var(--shift-soft);
	}
	.tone-none {
		--tone: var(--muted);
		--tone-soft: var(--line);
	}
</style>
