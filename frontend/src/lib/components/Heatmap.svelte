<script lang="ts">
	type Props = { title: string; cells: number[][]; max?: number };
	let { title, cells, max }: Props = $props();
	const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
	const top = $derived(max ?? Math.max(0.01, ...cells.flat()));
	const total = $derived(cells.flat().reduce((a, b) => a + b, 0));
</script>

<figure class="heatmap">
	<figcaption><strong>{title}</strong></figcaption>
	<svg viewBox="0 0 300 112" role="img" aria-label="{title}: average posts by weekday and hour">
		{#each cells as row, d (d)}
			<text x="0" y={d * 13 + 10} class="axis">{days[d]}</text>
			{#each row as value, h (h)}
				<rect x={26 + h * 11.3} y={d * 13} width="10.3" height="12" rx="1.5"
					style="opacity: {value === 0 ? 0.06 : 0.15 + 0.85 * Math.min(value / top, 1)}">
					<title>{days[d]} {h}:00 — {value} posts on an average week</title>
				</rect>
			{/each}
		{/each}
		{#each [0, 6, 12, 18, 23] as h (h)}
			<text x={26 + h * 11.3} y="106" class="axis">{h}h</text>
		{/each}
	</svg>
	{#if total === 0}<p class="empty">No imported activity in this period.</p>{/if}
</figure>

<style>
	.heatmap {
		margin: 0;
	}
	svg {
		width: 100%;
		height: auto;
		display: block;
		margin-top: 0.4rem;
	}
	rect {
		fill: var(--accent);
	}
	.axis {
		font-size: 8px;
		fill: var(--muted);
	}
	.empty {
		color: var(--muted);
		font-size: 0.82rem;
	}
</style>
