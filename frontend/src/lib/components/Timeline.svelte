<script lang="ts">
	import type { Band } from '#lib/api';
	import { extent, gapPath, missingCount, scale } from '#lib/chart';
	import { shortDate } from '#lib/format';

	type Props = {
		title: string;
		unit?: string;
		dates: string[];
		values: (number | null)[];
		baseline?: Band | null;
		/** Shaded date ranges, for example study phases. */
		phases?: { name: string; start: string; end: string | null }[];
	};
	let { title, unit = '', dates, values, baseline = null, phases = [] }: Props = $props();

	const W = 640;
	const H = 150;
	const pad = { l: 34, r: 8, t: 8, b: 20 };
	const domain = $derived(extent(values, baseline ? [baseline.low, baseline.high] : []));
	const x = $derived(scale([0, Math.max(dates.length - 1, 1)], [pad.l, W - pad.r]));
	const y = $derived(scale(domain, [H - pad.b, pad.t]));
	const missing = $derived(missingCount(values));
	const recorded = $derived(values.length - missing);
	const bands = $derived(
		phases
			.map((p) => {
				const from = Math.max(dates.findIndex((d) => d >= p.start), 0);
				const last = p.end ? dates.findLastIndex((d) => d <= p.end!) : dates.length - 1;
				return { name: p.name, from, to: last };
			})
			.filter((b) => b.to >= b.from)
	);
</script>

<figure class="timeline">
	<figcaption>
		<strong>{title}</strong>
		<span>{unit}{unit ? ' · ' : ''}{recorded} days recorded, {missing} missing</span>
	</figcaption>
	{#if recorded === 0}
		<p class="empty">Nothing recorded in this period.</p>
	{:else}
		<svg
			viewBox="0 0 {W} {H}"
			role="img"
			aria-label="{title}: {recorded} days recorded and {missing} missing between {dates[0]} and {dates.at(
				-1
			)}"
		>
			{#each bands as band, i (band.name + i)}
				<rect
					x={x(band.from)}
					y={pad.t}
					width={Math.max(x(band.to) - x(band.from), 2)}
					height={H - pad.b - pad.t}
					class="phase phase-{i % 2}"
				/>
				<text x={x(band.from) + 4} y={pad.t + 11} class="axis">{band.name}</text>
			{/each}
			{#if baseline}
				<rect
					x={pad.l}
					y={y(baseline.high)}
					width={W - pad.l - pad.r}
					height={Math.max(y(baseline.low) - y(baseline.high), 1)}
					class="usual"
				/>
				<line x1={pad.l} x2={W - pad.r} y1={y(baseline.median)} y2={y(baseline.median)} class="median" />
			{/if}
			<path d={gapPath(values, x, y)} class="line" />
			{#each values as value, i (i)}
				{#if value !== null}
					<circle cx={x(i)} cy={y(value)} r="2.2" class="dot">
						<title>{shortDate(dates[i])}: {value}</title>
					</circle>
				{/if}
			{/each}
			<text x={pad.l - 4} y={y(domain[1]) + 8} class="axis end">{domain[1].toFixed(1)}</text>
			<text x={pad.l - 4} y={y(domain[0])} class="axis end">{domain[0].toFixed(1)}</text>
			<text x={pad.l} y={H - 4} class="axis">{shortDate(dates[0])}</text>
			<text x={W - pad.r} y={H - 4} class="axis end">{shortDate(dates.at(-1) ?? dates[0])}</text>
		</svg>
		{#if baseline}
			<p class="key"><i></i> Shaded band: where most of your earlier days fall. Gaps are days without data.</p>
		{/if}
	{/if}
</figure>

<style>
	.timeline {
		margin: 0;
	}
	figcaption {
		display: flex;
		justify-content: space-between;
		gap: 1rem;
		flex-wrap: wrap;
		margin-bottom: 0.25rem;
	}
	figcaption span,
	.key,
	.empty {
		color: var(--muted);
		font-size: 0.82rem;
	}
	svg {
		width: 100%;
		height: auto;
		display: block;
	}
	.usual {
		fill: var(--accent-soft);
	}
	.median {
		stroke: var(--accent);
		stroke-dasharray: 3 3;
		stroke-width: 1;
	}
	.line {
		fill: none;
		stroke: var(--ink);
		stroke-width: 1.5;
	}
	.dot {
		fill: var(--ink);
	}
	.axis {
		font-size: 10px;
		fill: var(--muted);
	}
	.end {
		text-anchor: end;
	}
	.phase-0 {
		fill: var(--line);
		opacity: 0.45;
	}
	.phase-1 {
		fill: var(--accent-soft);
		opacity: 0.6;
	}
	.key {
		margin: 0.25rem 0 0;
	}
	.key i {
		display: inline-block;
		width: 0.9rem;
		height: 0.6rem;
		background: var(--accent-soft);
		vertical-align: baseline;
	}
</style>
