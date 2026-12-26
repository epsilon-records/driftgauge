<script lang="ts">
	import type { Correlation } from '#lib/api';
	import { extent, scale } from '#lib/chart';

	let { c }: { c: Correlation } = $props();
	const xs = $derived(c.points.map((p: number[]) => p[0]));
	const ys = $derived(c.points.map((p: number[]) => p[1]));
	const x = $derived(scale(extent(xs), [30, 232]));
	const y = $derived(scale(extent(ys), [120, 8]));
	const strength = $derived(
		c.rho === null
			? ''
			: Math.abs(c.rho) < 0.2
				? 'little or no link'
				: `${Math.abs(c.rho) < 0.5 ? 'a weak' : 'a clear'} tendency to ${c.rho > 0 ? 'rise together' : 'move in opposite directions'}`
	);
</script>

<figure class="scatter">
	<figcaption><strong>{c.label}</strong></figcaption>
	{#if c.rho === null}
		<p class="muted">{c.reason}</p>
	{:else}
		<svg viewBox="0 0 240 140" role="img" aria-label="{c.label}: {strength} over {c.n} days">
			<line x1="30" y1="120" x2="232" y2="120" class="axis-line" />
			<line x1="30" y1="8" x2="30" y2="120" class="axis-line" />
			{#each c.points as p, i (i)}
				<circle cx={x(p[0])} cy={y(p[1])} r="2.6" />
			{/each}
			<text x="131" y="136" class="axis mid">{c.x_label}</text>
			<text x="10" y="64" class="axis mid" transform="rotate(-90 10 64)">{c.y_label}</text>
		</svg>
		<p class="muted">
			{c.n} days: {strength} (rank correlation {c.rho.toFixed(2)}, plausible range
			{c.low?.toFixed(2)} to {c.high?.toFixed(2)}).
		</p>
	{/if}
</figure>

<style>
	.scatter {
		margin: 0;
	}
	svg {
		width: 100%;
		height: auto;
		display: block;
	}
	circle {
		fill: var(--accent);
		opacity: 0.55;
	}
	.axis-line {
		stroke: var(--line);
	}
	.axis {
		font-size: 9px;
		fill: var(--muted);
	}
	.mid {
		text-anchor: middle;
	}
	.muted {
		color: var(--muted);
		font-size: 0.85rem;
		margin: 0.3rem 0 0;
	}
</style>
