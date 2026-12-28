<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '#lib/api';
	import { number, shortDate } from '#lib/format';

	type Summary = {
		week_start: string;
		week_end: string;
		drift_index: number | null;
		checkin_days: number;
		mood: number | null;
		energy: number | null;
		sleep_hours: number | null;
		lines: string[];
	};
	let weeks = $state<Summary[] | null>(null);
	onMount(async () => (weeks = await api<Summary[]>('/summaries')));
</script>

<h1>Weekly summaries</h1>
<p class="lede">One short summary for each completed week, Monday to Sunday.</p>
<div class="stack">
	{#each weeks ?? [] as w (w.week_start)}
		<article class="card">
			<h2>{shortDate(w.week_start)} to {shortDate(w.week_end)}</h2>
			<ul>{#each w.lines as line (line)}<li>{line}</li>{/each}</ul>
			<p class="muted small">
				Drift index {number(w.drift_index)} · typical mood {number(w.mood)} · typical energy
				{number(w.energy)} · typical sleep {number(w.sleep_hours)} h
			</p>
		</article>
	{:else}
		<p class="muted">{weeks ? 'No summaries yet, or weekly summaries are switched off in Alerts.' : 'Loading…'}</p>
	{/each}
</div>

<style>
	ul {
		padding-left: 1.2rem;
		margin: 0 0 0.5rem;
	}
</style>
