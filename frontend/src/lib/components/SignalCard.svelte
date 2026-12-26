<script lang="ts">
	import type { Signal } from '#lib/api';

	let { signal, open = false }: { signal: Signal; open?: boolean } = $props();
	const state = $derived(
		signal.status !== 'assessed'
			? { text: 'Not enough data', tone: 'none' }
			: signal.persistent
				? { text: signal.direction === 'higher' ? 'Higher than usual' : 'Lower than usual', tone: 'shift' }
				: signal.flagged
					? { text: 'Possible change, not yet confirmed', tone: 'watch' }
					: { text: 'Usual', tone: 'calm' }
	);
</script>

<article class="signal tone-{state.tone}">
	<header>
		<h3>{signal.label}</h3>
		<span class="badge">{state.text}</span>
	</header>
	<p>{signal.summary}</p>
	<details {open}>
		<summary>What this is, how sure, and what else could explain it</summary>
		<p><strong>What it measures.</strong> {signal.measures}</p>
		{#if signal.confidence}<p><strong>How sure.</strong> {signal.confidence}</p>{/if}
		<p><strong>Other explanations to consider first.</strong></p>
		<ul>
			{#each signal.alternatives as alternative (alternative)}<li>{alternative}</li>{/each}
		</ul>
	</details>
</article>

<style>
	.signal {
		border: 1px solid var(--line);
		border-left: 4px solid var(--tone, var(--line));
		border-radius: var(--radius);
		padding: 0.9rem 1rem;
		background: var(--surface);
	}
	header {
		display: flex;
		justify-content: space-between;
		gap: 0.75rem;
		align-items: baseline;
		flex-wrap: wrap;
	}
	h3 {
		margin: 0;
		font-size: 1rem;
	}
	.badge {
		font-size: 0.78rem;
		padding: 0.1rem 0.5rem;
		border-radius: 999px;
		background: var(--tone-soft, var(--line));
		color: var(--ink);
		white-space: nowrap;
	}
	p {
		margin: 0.5rem 0 0;
	}
	details {
		margin-top: 0.5rem;
		font-size: 0.92rem;
	}
	summary {
		cursor: pointer;
		color: var(--accent);
	}
	ul {
		margin: 0.25rem 0 0;
		padding-left: 1.2rem;
	}
	.tone-calm {
		--tone: var(--calm);
		--tone-soft: var(--calm-soft);
	}
	.tone-watch {
		--tone: var(--watch);
		--tone-soft: var(--watch-soft);
	}
	.tone-shift {
		--tone: var(--shift);
		--tone-soft: var(--shift-soft);
	}
</style>
