<script lang="ts">
	import { download } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { session } from '#lib/session.svelte';

	let error = $state('');
	let done = $state('');
	async function get(format: 'html' | 'json') {
		error = done = '';
		try {
			await download(`/reports/current?format=${format}`, `driftgauge-report-${session.me?.today}.${format}`);
			done = 'Report downloaded to this device.';
		} catch (e) {
			error = (e as Error).message;
		}
	}
</script>

<h1>Report</h1>
<p class="lede">
	A summary you can download and, if you wish, show to a clinician yourself. DriftGauge never sends
	it to anyone.
</p>
<div class="card stack">
	<p>
		The report holds your drift index, each signal with its explanation and uncertainty, your
		check-ins from the last 28 days and the method used. Private notes are left out.
	</p>
	<div class="row">
		<button onclick={() => get('html')}>Download report (HTML, printable)</button>
		<button class="quiet" onclick={() => get('json')}>Download as data (JSON)</button>
	</div>
	{#if done}<Notice kind="ok"><span data-testid="report-done">{done}</span></Notice>{/if}
	{#if error}<Notice kind="error">{error}</Notice>{/if}
	<p class="muted small">
		The report describes your data compared with your own past. It has not been clinically validated
		and does not diagnose.
	</p>
</div>
