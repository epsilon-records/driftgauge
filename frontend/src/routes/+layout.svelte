<script lang="ts">
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '#lib/api';
	import { loadIdentity, signOutOfEpsilonId, signedInWithEpsilonId, userButton } from '#lib/identity';
	import { refresh, session } from '#lib/session.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	const open = ['/login'];
	const links = [
		['/', 'Dashboard'],
		['/checkin', 'Check-in'],
		['/import', 'Import'],
		['/alerts', 'Alerts'],
		['/summaries', 'Weekly'],
		['/memoir', 'Memoir'],
		['/study', 'Study journal'],
		['/meals', 'Meals'],
		['/report', 'Report'],
		['/privacy', 'Privacy'],
		['/account', 'Account']
	];
	const isOpen = $derived(open.includes(page.url.pathname));

	onMount(async () => {
		await loadIdentity().catch(() => null);
		const me = await refresh();
		if (!me && !open.includes(page.url.pathname)) goto('/login');
	});

	async function signOut() {
		await api('/auth/logout', { method: 'POST' }).catch(() => {});
		await signOutOfEpsilonId().catch(() => {});
		session.me = null;
		goto('/login');
	}
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>DriftGauge</title>
</svelte:head>

<a class="skip" href="#main">Skip to content</a>
<header class="top">
	<a class="brand" href="/">DriftGauge</a>
	{#if session.me}
		<nav aria-label="Main">
			{#each links as [href, text] (href)}
				<a {href} aria-current={page.url.pathname === href ? 'page' : undefined}>{text}</a>
			{/each}
		</nav>
		{#if signedInWithEpsilonId()}<div {@attach userButton}></div>{/if}
		<button class="quiet" onclick={signOut}>Sign out</button>
	{/if}
</header>
{#if session.me?.demo}
	<p class="demo" data-testid="demo-banner">
		Synthetic demonstration. Every value in this account was generated; no real person's data is shown.
	</p>
{:else if session.me?.demo_mode}
	<p class="demo" data-testid="demo-banner">
		Demonstration server. Use made-up data only: this build has had no security or clinical review.
	</p>
{/if}
<main id="main">
	{#if session.ready && (session.me || isOpen)}
		{@render children()}
	{:else if !session.ready}
		<p class="muted">Loading…</p>
	{/if}
</main>
<footer>
	DriftGauge compares your own data with your own past. It does not diagnose and is not a substitute
	for professional care.
</footer>

<style>
	.skip {
		position: absolute;
		left: -999rem;
	}
	.skip:focus {
		left: 0.5rem;
		top: 0.5rem;
		background: var(--surface);
		padding: 0.5rem;
		z-index: 2;
	}
	.top {
		display: flex;
		gap: 1rem;
		align-items: center;
		flex-wrap: wrap;
		padding: 0.7rem 1.2rem;
		border-bottom: 1px solid var(--line);
		background: var(--surface);
	}
	.brand {
		font-weight: 700;
		color: var(--ink);
		text-decoration: none;
		letter-spacing: -0.01em;
	}
	nav {
		display: flex;
		gap: 0.2rem;
		flex-wrap: wrap;
		flex: 1;
	}
	nav a {
		padding: 0.3rem 0.6rem;
		border-radius: 6px;
		color: var(--muted);
		text-decoration: none;
		font-size: 0.93rem;
	}
	nav a[aria-current='page'] {
		background: var(--accent-soft);
		color: var(--ink);
	}
	.demo {
		margin: 0;
		padding: 0.45rem 1.2rem;
		background: var(--watch-soft);
		font-size: 0.88rem;
	}
	main {
		max-width: 68rem;
		margin: 0 auto;
		padding: 1.5rem 1.2rem 3rem;
	}
	footer {
		max-width: 68rem;
		margin: 0 auto;
		padding: 1rem 1.2rem 2rem;
		color: var(--muted);
		font-size: 0.82rem;
	}
</style>
