<script lang="ts">
	import { onMount } from 'svelte';
	import { api, ApiError, download, type Checkin } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { shortDate, wordCount } from '#lib/format';

	type Chapter = {
		id: string;
		title: string;
		body?: string;
		period_start: string | null;
		period_end: string | null;
		linked_dates: string[];
		words: number;
		updated_at: string;
		links?: (Checkin & { date: string })[];
	};
	type Revision = { id: string; saved_at: string; title: string; body: string; words: number };

	let chapters = $state<Chapter[]>([]);
	let current = $state<Chapter | null>(null);
	let revisions = $state<Revision[]>([]);
	let checkins = $state<Checkin[]>([]);
	let needsConsent = $state(false);
	let message = $state('');
	let error = $state('');

	// The life timeline: chapters with a date, oldest first.
	const timeline = $derived(
		chapters.filter((c) => c.period_start).sort((a, b) => a.period_start!.localeCompare(b.period_start!))
	);

	async function load() {
		try {
			chapters = await api<Chapter[]>('/memoir/chapters');
			checkins = await api<Checkin[]>('/checkins').catch(() => []);
		} catch (e) {
			if (e instanceof ApiError && e.status === 403) needsConsent = true;
			else error = (e as Error).message;
		}
	}
	onMount(load);

	async function open(id: string) {
		message = error = '';
		current = await api<Chapter>(`/memoir/chapters/${id}`);
		revisions = await api<Revision[]>(`/memoir/chapters/${id}/revisions`);
	}

	function blank() {
		message = error = '';
		revisions = [];
		current = { id: '', title: '', body: '', period_start: null, period_end: null, linked_dates: [], words: 0, updated_at: '' };
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (!current) return;
		const body = {
			title: current.title,
			body: current.body ?? '',
			period_start: current.period_start || null,
			period_end: current.period_end || null,
			linked_dates: current.linked_dates
		};
		try {
			const saved = current.id
				? await api<Chapter>(`/memoir/chapters/${current.id}`, { method: 'PUT', body })
				: await api<Chapter>('/memoir/chapters', { body });
			await load();
			await open(saved.id);
			message = 'Chapter saved. The earlier version is kept in the revision history.';
		} catch (e) {
			error = (e as Error).message;
		}
	}

	async function restore(r: Revision) {
		if (!current) return;
		await api(`/memoir/chapters/${current.id}/revisions/${r.id}/restore`, { method: 'POST' });
		await open(current.id);
		message = 'Earlier version restored.';
	}

	async function remove() {
		if (!current?.id || !confirm('Delete this chapter and its revision history?')) return;
		await api(`/memoir/chapters/${current.id}`, { method: 'DELETE' });
		current = null;
		await load();
	}

	async function eraseAll() {
		if (!confirm('Erase the whole memoir, including every revision? This cannot be undone.')) return;
		await api('/memoir', { method: 'DELETE' });
		current = null;
		await load();
		message = 'Your memoir has been erased.';
	}

	function toggleLink(date: string) {
		if (!current) return;
		current.linked_dates = current.linked_dates.includes(date)
			? current.linked_dates.filter((d) => d !== date)
			: [...current.linked_dates, date];
	}
</script>

<h1>Memoir</h1>
<p class="lede">
	A private place to write your own story. Every word is yours: nothing is generated or suggested,
	nothing is shared, and nothing is used to train a model.
</p>
{#if needsConsent}
	<Notice>Turn on "Memoir" in <a href="/privacy">Privacy</a> to start writing.</Notice>
{:else}
	<div class="stack">
		{#if message}<Notice kind="ok"><span data-testid="memoir-message">{message}</span></Notice>{/if}
		{#if error}<Notice kind="error">{error}</Notice>{/if}
		<div class="layout">
			<aside class="card stack">
				<h2>Chapters</h2>
				{#each chapters as c (c.id)}
					<button class="quiet chapter" onclick={() => open(c.id)} aria-current={current?.id === c.id}>
						<strong>{c.title}</strong>
						<span class="muted small">{c.words} words{c.period_start ? ` · ${c.period_start.slice(0, 4)}` : ''}</span>
					</button>
				{:else}
					<p class="muted">No chapters yet.</p>
				{/each}
				<button onclick={blank}>New chapter</button>
				{#if timeline.length}
					<h2>Timeline</h2>
					<ol class="timeline">
						{#each timeline as c (c.id)}
							<li><span class="muted small">{c.period_start}{c.period_end ? ` to ${c.period_end}` : ''}</span><br />{c.title}</li>
						{/each}
					</ol>
				{/if}
				<div class="row">
					<button class="quiet" onclick={() => download('/memoir/export', 'my-memoir.md')}>Download the book</button>
					<button class="danger" onclick={eraseAll}>Erase memoir</button>
				</div>
			</aside>

			{#if current}
				<form class="card stack" onsubmit={save}>
					<label>Chapter title <input bind:value={current.title} maxlength="200" required /></label>
					<label>Text
						<textarea class="body" bind:value={current.body} aria-describedby="count"></textarea>
					</label>
					<p id="count" class="muted small">{wordCount(current.body ?? '')} words</p>
					<div class="field-row">
						<label>Period from <input type="date" bind:value={current.period_start} /></label>
						<label>Period to <input type="date" bind:value={current.period_end} /></label>
					</div>
					{#if checkins.length}
						<fieldset>
							<legend>Link journal days you choose (your recent check-ins)</legend>
							<div class="row">
								{#each checkins.slice(-14) as c (c.date)}
									<label class="check small">
										<input type="checkbox" checked={current.linked_dates.includes(c.date)}
											onchange={() => toggleLink(c.date)} />
										{shortDate(c.date)}
									</label>
								{/each}
							</div>
						</fieldset>
					{/if}
					{#if current.links?.length}
						<ul class="small">
							{#each current.links as l (l.date)}
								<li>{shortDate(l.date)}: mood {l.mood ?? '–'}{l.note ? `, "${l.note}"` : ''}</li>
							{/each}
						</ul>
					{/if}
					<div class="row">
						<button>Save chapter</button>
						{#if current.id}<button type="button" class="danger" onclick={remove}>Delete chapter</button>{/if}
					</div>
					{#if revisions.length}
						<details>
							<summary>Revision history ({revisions.length})</summary>
							<ul class="revisions">
								{#each revisions as r, i (r.id)}
									<li>
										{r.saved_at.slice(0, 16).replace('T', ' ')} · {r.words} words
										{#if i > 0}<button type="button" class="quiet" onclick={() => restore(r)}>Restore this version</button>{:else}<span class="muted">(current)</span>{/if}
									</li>
								{/each}
							</ul>
						</details>
					{/if}
				</form>
			{:else}
				<div class="card muted">Choose a chapter or start a new one.</div>
			{/if}
		</div>
	</div>
{/if}

<style>
	.layout {
		display: grid;
		gap: 1rem;
		grid-template-columns: minmax(14rem, 1fr) 2.4fr;
		align-items: start;
	}
	@media (max-width: 760px) {
		.layout {
			grid-template-columns: 1fr;
		}
	}
	.chapter {
		display: grid;
		text-align: left;
		width: 100%;
	}
	.chapter[aria-current='true'] {
		background: var(--accent-soft);
	}
	.body {
		min-height: 22rem;
		font-family: Georgia, 'Times New Roman', serif;
		font-size: 1.05rem;
		line-height: 1.7;
	}
	.timeline {
		margin: 0;
		padding-left: 1.1rem;
		border-left: 2px solid var(--line);
		list-style: none;
	}
	.timeline li {
		margin-bottom: 0.5rem;
	}
	fieldset {
		border: 1px solid var(--line);
		border-radius: var(--radius);
	}
	.revisions {
		padding-left: 1.1rem;
	}
	.revisions li {
		margin: 0.3rem 0;
	}
</style>
