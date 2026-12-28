<script lang="ts">
	import { api, type Me } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { signedInWithEpsilonId, userProfile } from '#lib/identity';
	import { session } from '#lib/session.svelte';

	let timezone = $state(session.me?.timezone ?? 'UTC');
	let message = $state('');
	let error = $state('');

	async function save(event: SubmitEvent) {
		event.preventDefault();
		message = error = '';
		try {
			session.me = await api<Me>('/account/settings', { method: 'PUT', body: { timezone } });
			message = 'Saved.';
		} catch (e) {
			error = (e as Error).message;
		}
	}
</script>

<h1>Account</h1>
<div class="stack">
	<form class="card stack" onsubmit={save}>
		<h2>Time zone</h2>
		<p class="muted">Used to work out which day and hour your activity belongs to.</p>
		<label>Time zone <input bind:value={timezone} required data-testid="timezone" /></label>
		{#if message}<Notice kind="ok">{message}</Notice>{/if}
		{#if error}<Notice kind="error">{error}</Notice>{/if}
		<div><button>Save</button></div>
	</form>
	<section class="stack">
		<h2>Epsilon ID profile</h2>
		{#if signedInWithEpsilonId()}
			<p class="muted">
				Your name, email and sign-in security belong to your Epsilon ID. Changes here apply to
				every Epsilon product. Nothing from your check-ins, mood, memoir, study journal or
				meals is stored in this profile.
			</p>
			<div {@attach userProfile} data-testid="epsilon-id-profile"></div>
		{:else}
			<p class="muted" data-testid="no-profile">
				This is a synthetic demo account. It has no Epsilon ID profile.
			</p>
		{/if}
	</section>
</div>
