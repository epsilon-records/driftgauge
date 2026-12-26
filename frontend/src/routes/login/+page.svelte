<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { api, type Me } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { loadIdentity, signInForm, type IdentityConfig } from '#lib/identity';
	import { session } from '#lib/session.svelte';

	let error = $state('');
	let busy = $state(false);
	let config = $state<IdentityConfig | null>(null);

	onMount(async () => {
		try {
			config = await loadIdentity();
		} catch {
			error = 'The server could not be reached.';
		}
	});

	async function openDemo(fresh: boolean) {
		busy = true;
		error = '';
		try {
			session.me = await api<Me>('/auth/demo', { body: { fresh } });
			goto(fresh ? '/privacy' : '/');
		} catch (e) {
			error = (e as Error).message;
		} finally {
			busy = false;
		}
	}
</script>

<div class="narrow stack">
	<div>
		<h1>Sign in</h1>
		<p class="lede">See how your recent days compare with your own usual.</p>
	</div>
	{#if config?.configured}
		<div {@attach signInForm} data-testid="epsilon-id-sign-in"></div>
		<p class="muted">
			You sign in with your Epsilon ID. DriftGauge keeps no password, and nothing about your
			wellbeing is added to your Epsilon ID profile.
		</p>
	{:else if config}
		<Notice kind="info">
			<span data-testid="epsilon-id-missing">
				Epsilon ID sign-in is not set up on this server yet.
			</span>
		</Notice>
	{/if}
	{#if error}<Notice kind="error">{error}</Notice>{/if}
	{#if config?.demo}
		<div class="card stack">
			<p>This is a demo with made-up data. No account is needed.</p>
			<button class="quiet" onclick={() => openDemo(false)} disabled={busy} data-testid="open-demo">
				Open the synthetic demo account
			</button>
			<button
				class="quiet"
				onclick={() => openDemo(true)}
				disabled={busy}
				data-testid="open-fresh-demo"
			>
				Start an empty private demo account
			</button>
		</div>
	{/if}
</div>

<style>
	.narrow {
		max-width: 26rem;
		margin: 2rem auto;
	}
</style>
