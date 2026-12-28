<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api, download, type Consent } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { signOutOfEpsilonId } from '#lib/identity';
	import { session } from '#lib/session.svelte';

	type Audit = { action: string; at: string; detail: Record<string, unknown> };
	let consents = $state<Consent[]>([]);
	let audit = $state<Audit[]>([]);
	let confirmation = $state('');
	let error = $state('');
	let message = $state('');
	const welcome = $derived(page.url.searchParams.has('welcome'));

	async function load() {
		[consents, audit] = await Promise.all([api<Consent[]>('/consents'), api<Audit[]>('/privacy/audit')]);
	}
	onMount(load);

	async function toggle(c: Consent) {
		error = message = '';
		if (c.granted) {
			if (!confirm(`Turn off "${c.title}"? Everything stored for it will be erased now.`)) return;
			const out = await api<{ rows_erased: number }>(`/consents/${c.purpose}/withdraw`, { method: 'POST' });
			message = `"${c.title}" is off. ${out.rows_erased} stored items were erased.`;
		} else {
			await api(`/consents/${c.purpose}/grant`, { method: 'POST' });
			message = `"${c.title}" is on.`;
		}
		await load();
	}

	async function erase(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		if (!confirm('Delete your account and everything in it? This cannot be undone.')) return;
		try {
			await api('/privacy/delete-account', { body: { confirm: confirmation } });
			await signOutOfEpsilonId().catch(() => {});
			session.me = null;
			goto('/login?deleted=1');
		} catch (e) {
			error = (e as Error).message;
		}
	}
</script>

<h1>Privacy and your data</h1>
<p class="lede">
	You decide what DriftGauge may store, one purpose at a time. Turning a purpose off erases its data
	immediately.
</p>
<div class="stack">
	{#if welcome}
		<Notice>Welcome. Nothing is switched on yet. Choose what you want to use below.</Notice>
	{/if}
	{#if message}<Notice kind="ok"><span data-testid="privacy-message">{message}</span></Notice>{/if}
	<section class="card stack">
		<h2>What you have agreed to</h2>
		{#each consents as c (c.purpose)}
			<div class="consent">
				<div>
					<strong>{c.title}</strong>
					<p class="muted small">{c.description}</p>
				</div>
				<button class={c.granted ? 'quiet' : ''} onclick={() => toggle(c)} aria-pressed={c.granted}
					data-testid="consent-{c.purpose}">
					{c.granted ? 'Turn off and erase' : 'Turn on'}
				</button>
			</div>
		{/each}
	</section>

	<section class="card stack">
		<h2>Take your data with you</h2>
		<p>Download everything held about you in one readable file.</p>
		<div><button onclick={() => download('/privacy/export', 'driftgauge-my-data.json')}>Download my data</button></div>
	</section>

	<section class="card">
		<h2>What has been done with your data</h2>
		{#if audit.length}
			<table>
				<tbody>
					{#each audit.slice(0, 20) as a (a.at + a.action)}
						<tr><td>{a.at.slice(0, 16).replace('T', ' ')}</td><td>{a.action.replaceAll('_', ' ')}</td></tr>
					{/each}
				</tbody>
			</table>
		{:else}<p class="muted">Nothing yet.</p>{/if}
	</section>

	<form class="card stack" onsubmit={erase}>
		<h2>Delete your account</h2>
		<p>
			Removes everything DriftGauge stores for you, now. This cannot be undone. Your Epsilon ID
			itself is separate and stays as it is.
		</p>
		<label>Type DELETE to confirm
			<input bind:value={confirmation} autocomplete="off" required pattern="DELETE" />
		</label>
		{#if error}<Notice kind="error">{error}</Notice>{/if}
		<div><button class="danger">Delete my account and data</button></div>
	</form>
</div>

<style>
	.consent {
		display: flex;
		gap: 1rem;
		justify-content: space-between;
		align-items: flex-start;
		border-bottom: 1px solid var(--line);
		padding-bottom: 0.75rem;
	}
	.consent:last-child {
		border: 0;
		padding: 0;
	}
	.consent p {
		margin: 0.15rem 0 0;
	}
	.consent button {
		white-space: nowrap;
	}
</style>
