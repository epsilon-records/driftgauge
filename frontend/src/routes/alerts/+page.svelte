<script lang="ts">
	import { onMount } from 'svelte';
	import { api, type Alert } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import SignalCard from '#lib/components/SignalCard.svelte';

	type Settings = { enabled: boolean; min_effect: number; min_signals: number; weekly_summary: boolean };
	let settings = $state<Settings | null>(null);
	let alerts = $state<Alert[]>([]);
	let message = $state('');

	onMount(async () => {
		[settings, alerts] = await Promise.all([
			api<Settings>('/alerts/settings'),
			api<Alert[]>('/alerts')
		]);
	});

	async function save(event: SubmitEvent) {
		event.preventDefault();
		settings = await api<Settings>('/alerts/settings', { method: 'PUT', body: settings });
		message = 'Settings saved.';
	}
</script>

<h1>Alerts</h1>
<p class="lede">
	An alert appears here and on your dashboard only. Nothing is emailed, and nobody else is told.
</p>
<div class="stack">
	{#if settings}
		<form class="card stack" onsubmit={save}>
			<h2>Settings</h2>
			<label class="check"><input type="checkbox" bind:checked={settings.enabled} /> Show alerts</label>
			<div class="field-row">
				<label>How large a change counts ({settings.min_effect.toFixed(1)}× your normal variation)
					<input type="range" min="1" max="4" step="0.1" bind:value={settings.min_effect} />
				</label>
				<label>How many signals must change together
					<input type="number" min="1" max="6" bind:value={settings.min_signals} />
				</label>
			</div>
			<label class="check">
				<input type="checkbox" bind:checked={settings.weekly_summary} /> Prepare weekly summaries
			</label>
			<p class="muted small">Lower thresholds mean more alerts, and more of them will be ordinary variation.</p>
			{#if message}<Notice kind="ok">{message}</Notice>{/if}
			<div><button>Save settings</button></div>
		</form>
	{/if}
	<section class="stack">
		<h2>Past alerts</h2>
		{#each alerts as a (a.id)}
			<article class="card stack">
				<h3>{a.as_of}: {a.headline}</h3>
				<p>{a.pattern_text} {a.self_report}</p>
				<div class="grid">
					{#each a.signals as s (s.key)}<SignalCard signal={s} />{/each}
				</div>
			</article>
		{:else}
			<p class="muted">No alerts so far.</p>
		{/each}
	</section>
</div>

<style>
	h3 {
		margin: 0;
		font-size: 1rem;
	}
</style>
