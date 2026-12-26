<script lang="ts">
	import type { Snippet } from 'svelte';
	type Props = { kind?: 'info' | 'error' | 'ok' | 'demo'; children: Snippet };
	let { kind = 'info', children }: Props = $props();
</script>

<div class="notice {kind}" role={kind === 'error' ? 'alert' : 'status'}>{@render children()}</div>

<style>
	.notice {
		border-left: 4px solid var(--muted);
		background: var(--surface-2);
		padding: 0.7rem 0.9rem;
		border-radius: var(--radius);
		font-size: 0.92rem;
	}
	.error {
		border-color: var(--danger);
	}
	.ok {
		border-color: var(--calm);
	}
	.demo {
		border-color: var(--watch);
		background: var(--watch-soft);
	}
</style>
