<script lang="ts">
	import { onMount } from 'svelte';
	import { api, type Dashboard } from '#lib/api';
	import DriftDial from '#lib/components/DriftDial.svelte';
	import Heatmap from '#lib/components/Heatmap.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import Scatter from '#lib/components/Scatter.svelte';
	import SignalCard from '#lib/components/SignalCard.svelte';
	import Timeline from '#lib/components/Timeline.svelte';

	let d = $state<Dashboard | null>(null);
	let error = $state('');

	const order = (s: { persistent: boolean; flagged: boolean; status: string }) =>
		s.persistent ? 0 : s.flagged ? 1 : s.status === 'assessed' ? 2 : 3;
	const signals = $derived(d ? [...d.signals].sort((a, b) => order(a) - order(b)) : []);
	const heatMax = $derived(d ? Math.max(0.01, ...d.heatmap.recent.flat(), ...d.heatmap.usual.flat()) : 1);
	const charts = [
		['mood', 'Mood check-in', '1 to 10'],
		['sleep_hours', 'Sleep', 'hours'],
		['energy', 'Energy check-in', '1 to 10'],
		['post_count', 'Posting frequency', 'posts per day']
	];

	async function load() {
		try {
			d = await api<Dashboard>('/dashboard');
		} catch (e) {
			error = (e as Error).message;
		}
	}
	onMount(load);

	async function acknowledge() {
		if (!d?.alert) return;
		await api(`/alerts/${d.alert.id}/acknowledge`, { method: 'POST' });
		d.alert.acknowledged = true;
	}
</script>

<h1>Your dashboard</h1>
{#if error}<Notice kind="error">{error}</Notice>{/if}
{#if d}
	<p class="lede">
		The last 7 days compared with your own earlier 8 weeks, as of {d.as_of}.
		{d.data.posts} posts and {d.data.checkins} check-ins are in view.
	</p>
	<div class="stack">
		{#if d.data.posts === 0 && d.data.checkins === 0}
			<Notice>
				Nothing to show yet. Turn on what you want to use in <a href="/privacy">Privacy</a>, then
				<a href="/import">import your own activity</a> or add a <a href="/checkin">check-in</a>.
			</Notice>
		{/if}

		<section class="overview">
			<div class="card">
				<h2>Drift index</h2>
				<DriftDial index={d.drift.index} low={d.drift.low} high={d.drift.high} level={d.drift.level}
					assessed={d.drift.assessed} total={d.drift.total_signals} />
			</div>
			<div class="card stack" data-testid="overview">
				<h2>What this means</h2>
				<p>{d.drift.pattern_text}</p>
				<p>{d.drift.self_report}</p>
				<p class="muted small">
					The index is the average size of the change across your signals, on a 0 to 100 scale. It
					describes data, not you.
				</p>
			</div>
		</section>

		{#if d.alert}
			<section class="card alert stack" data-testid="alert" aria-labelledby="alert-title">
				<h2 id="alert-title">{d.alert.headline}</h2>
				<p>{d.alert.pattern_text}</p>
				<p>{d.alert.self_report}</p>
				<ul>
					{#each d.alert.signals as s (s.key)}<li>{s.summary}</li>{/each}
				</ul>
				<p>
					<a href="#signals-title">What each signal measures, how sure it is, and what else could explain it</a>
				</p>
				<p class="small muted">{d.alert.disclaimer}</p>
				<div class="row">
					{#if d.alert.acknowledged}
						<span class="muted">Marked as seen.</span>
					{:else}
						<button class="quiet" onclick={acknowledge}>Mark as seen</button>
					{/if}
					<a href="/alerts">Alert settings</a>
				</div>
			</section>
		{/if}

		<section aria-labelledby="signals-title">
			<h2 id="signals-title">Signals, each explained</h2>
			<div class="grid">
				{#each signals as s (s.key)}<SignalCard signal={s} />{/each}
			</div>
		</section>

		<section class="card stack" aria-labelledby="timeline-title">
			<h2 id="timeline-title">Your last 90 days against your personal baseline</h2>
			<div class="grid wide">
				{#each charts as [key, title, unit] (key)}
					<Timeline {title} {unit} dates={d.timeline.dates} values={d.timeline.series[key]}
						baseline={d.timeline.baseline[key] ?? null} />
				{/each}
			</div>
		</section>

		<section class="card stack" aria-labelledby="heat-title">
			<h2 id="heat-title">When you post</h2>
			<div class="grid wide">
				<Heatmap title="Last 4 weeks" cells={d.heatmap.recent} max={heatMax} />
				<Heatmap title="The 8 weeks before" cells={d.heatmap.usual} max={heatMax} />
			</div>
		</section>

		<section class="card stack" aria-labelledby="corr-title">
			<h2 id="corr-title">What moved together</h2>
			<p class="muted small">{d.correlation_note}</p>
			<div class="grid">
				{#each d.correlations as c (c.label)}<Scatter {c} />{/each}
			</div>
		</section>

		<Notice>{d.disclaimer}</Notice>
	</div>
{:else if !error}
	<p class="muted">Loading…</p>
{/if}

<style>
	.overview {
		display: grid;
		gap: 1rem;
		grid-template-columns: minmax(15rem, 1fr) 2fr;
	}
	@media (max-width: 720px) {
		.overview {
			grid-template-columns: 1fr;
		}
	}
	.alert {
		border-left: 4px solid var(--shift);
	}
	.alert ul {
		margin: 0;
		padding-left: 1.2rem;
	}
	.wide {
		grid-template-columns: repeat(auto-fit, minmax(22rem, 1fr));
	}
	@media (max-width: 480px) {
		.wide {
			grid-template-columns: 1fr;
		}
	}
</style>
