<script lang="ts">
	import { onMount } from 'svelte';
	import { api, download } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { session } from '#lib/session.svelte';

	type Batch = {
		id: string;
		source: string;
		imported: number;
		duplicates: number;
		excluded_third_party: number;
		range_start: string | null;
		range_end: string | null;
	};
	let batches = $state<Batch[]>([]);
	let files = $state<FileList | null>(null);
	let result = $state<Batch | null>(null);
	let error = $state('');
	let busy = $state(false);

	async function load() {
		batches = await api<Batch[]>('/imports').catch(() => []);
	}
	onMount(load);

	async function upload(event: SubmitEvent) {
		event.preventDefault();
		if (!files?.length) return;
		busy = true;
		error = '';
		result = null;
		try {
			const form = new FormData();
			form.append('file', files[0]);
			result = await api<Batch>('/imports', { form });
			await load();
		} catch (e) {
			error = (e as Error).message;
		} finally {
			busy = false;
		}
	}

	async function remove(id: string) {
		await api(`/imports/${id}`, { method: 'DELETE' });
		await load();
	}
</script>

<h1>Import your own activity</h1>
<p class="lede">
	Upload an export of posts you wrote yourself. Each post is reduced to a few numbers (length, tone
	from a word list, time of day) and the text is then discarded. Reposts and anything written by
	other people are left out.
</p>
<div class="stack">
	<form class="card stack" onsubmit={upload}>
		<label>Export file
			<input type="file" accept=".json,.js,.csv" bind:files required />
		</label>
		<p class="muted small">
			Accepted: an X/Twitter archive <code>tweets.js</code>, a Mastodon <code>outbox.json</code>, or
			a DriftGauge JSON or CSV file with <code>created_at</code> and <code>text</code>.
		</p>
		{#if session.me?.demo_mode}
			<p class="small">
				No file to hand?
				<button type="button" class="quiet"
					onclick={() => download('/demo/sample-export', 'synthetic-export.json')}>
					Download a synthetic sample export
				</button>
			</p>
		{/if}
		{#if error}<Notice kind="error">{error}</Notice>{/if}
		{#if result}
			<Notice kind="ok">
				<span data-testid="import-result">
					Imported {result.imported} posts. Skipped {result.duplicates} already imported and
					{result.excluded_third_party} written by other people.
				</span>
			</Notice>
		{/if}
		<button disabled={busy}>{busy ? 'Importing…' : 'Import'}</button>
	</form>
	<section class="card">
		<h2>Your imports</h2>
		{#if batches.length}
			<table>
				<thead><tr><th>Source</th><th>Covers</th><th>Posts</th><th>Left out</th><th></th></tr></thead>
				<tbody>
					{#each batches as b (b.id)}
						<tr>
							<td>{b.source}</td><td>{b.range_start ?? '–'} to {b.range_end ?? '–'}</td>
							<td>{b.imported}</td><td>{b.excluded_third_party}</td>
							<td><button class="quiet" onclick={() => remove(b.id)}>Delete</button></td>
						</tr>
					{/each}
				</tbody>
			</table>
		{:else}
			<p class="muted">Nothing imported yet.</p>
		{/if}
	</section>
</div>
