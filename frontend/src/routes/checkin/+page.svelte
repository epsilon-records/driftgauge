<script lang="ts">
	import { onMount } from 'svelte';
	import { api, type Checkin } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { number, shortDate } from '#lib/format';
	import { session } from '#lib/session.svelte';

	let day = $state(session.me?.today ?? '');
	let mood = $state(5);
	let energy = $state(5);
	let sleep = $state<number | null>(null);
	let activity = $state<number | null>(null);
	let note = $state('');
	let recent = $state<Checkin[]>([]);
	let message = $state('');
	let error = $state('');

	async function load() {
		try {
			recent = (await api<Checkin[]>('/checkins')).reverse().slice(0, 14);
		} catch (e) {
			error = (e as Error).message;
		}
	}
	onMount(load);

	async function save(event: SubmitEvent) {
		event.preventDefault();
		error = message = '';
		try {
			await api(`/checkins/${day}`, {
				method: 'PUT',
				body: { mood, energy, sleep_hours: sleep, activity_minutes: activity, note: note || null }
			});
			message = `Check-in saved for ${shortDate(day)}.`;
			note = '';
			await load();
		} catch (e) {
			error = (e as Error).message;
		}
	}

	async function remove(date: string) {
		await api(`/checkins/${date}`, { method: 'DELETE' });
		await load();
	}
</script>

<h1>Daily check-in</h1>
<p class="lede">Optional, takes a few seconds. Skipped days are simply missing; nothing is assumed.</p>
<div class="grid">
	<form class="card stack" onsubmit={save}>
		<label>Day <input type="date" bind:value={day} max={session.me?.today} required /></label>
		<label>Mood: {mood} of 10
			<input type="range" min="1" max="10" bind:value={mood} aria-label="Mood from 1 to 10" />
		</label>
		<label>Energy: {energy} of 10
			<input type="range" min="1" max="10" bind:value={energy} aria-label="Energy from 1 to 10" />
		</label>
		<div class="field-row">
			<label>Sleep (hours) <input type="number" min="0" max="24" step="0.5" bind:value={sleep} /></label>
			<label>Activity (minutes)
				<input type="number" min="0" max="1440" step="5" bind:value={activity} />
			</label>
		</div>
		<label>Private note (optional, encrypted)
			<textarea bind:value={note} maxlength="4000"></textarea>
		</label>
		{#if error}<Notice kind="error">{error}</Notice>{/if}
		{#if message}<Notice kind="ok">{message}</Notice>{/if}
		<button>Save check-in</button>
	</form>
	<section class="card">
		<h2>Recent check-ins</h2>
		{#if recent.length}
			<table>
				<thead><tr><th>Day</th><th>Mood</th><th>Energy</th><th>Sleep</th><th>Activity</th><th></th></tr></thead>
				<tbody>
					{#each recent as c (c.date)}
						<tr>
							<td>{shortDate(c.date)}</td><td>{c.mood ?? '–'}</td><td>{c.energy ?? '–'}</td>
							<td>{number(c.sleep_hours)}</td><td>{c.activity_minutes ?? '–'}</td>
							<td><button class="quiet" onclick={() => remove(c.date)} aria-label="Delete check-in for {c.date}">Delete</button></td>
						</tr>
					{/each}
				</tbody>
			</table>
		{:else}
			<p class="muted">No check-ins yet.</p>
		{/if}
	</section>
</div>
