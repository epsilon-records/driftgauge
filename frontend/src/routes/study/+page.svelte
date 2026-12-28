<script lang="ts">
	import { onMount } from 'svelte';
	import { api, ApiError, download } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import Timeline from '#lib/components/Timeline.svelte';
	import { number, toList } from '#lib/format';
	import { session } from '#lib/session.svelte';

	type Question = { id: string; text: string; kind: 'scale' | 'number' | 'yesno' | 'text' };
	type Phase = { name: string; kind: 'baseline' | 'observation'; start: string; end: string | null };
	type Protocol = { title: string; clinician: string; questions: Question[]; phases: Phase[]; notes: string };
	type Stat = { days: number; recorded: number; missing: number; median: number | null; low: number | null; high: number | null };
	type Summary = {
		measures: Record<string, string>;
		phases: (Phase & { days: number; entries: number; confounder_days: number; adverse_days: number; measures: Record<string, Stat> })[];
		series: Record<string, (number | null)[]> & { dates?: string[] };
		notice: string;
	};

	let template = $state<{ questions: Question[]; confounders: string[]; notice: string } | null>(null);
	let protocol = $state<Protocol>({ title: 'My observation journal', clinician: '', questions: [], phases: [], notes: '' });
	let summary = $state<Summary | null>(null);
	let needsConsent = $state(false);
	let message = $state('');
	let error = $state('');

	let day = $state(session.me?.today ?? '');
	let entry = $state({ mood: 5, energy: 5, sleep_hours: null as number | null, meals: '', adverse: '' });
	let confounders = $state<string[]>([]);
	let otherConfounders = $state('');
	let answers = $state<Record<string, number | boolean | string | null>>({});

	async function load() {
		try {
			template = await api('/study/template');
			protocol = (await api<Protocol | null>('/study/protocol')) ?? protocol;
			summary = await api<Summary>('/study/summary');
		} catch (e) {
			if (e instanceof ApiError && e.status === 403) needsConsent = true;
			else error = (e as Error).message;
		}
	}
	onMount(load);

	async function saveProtocol(event: SubmitEvent) {
		event.preventDefault();
		error = message = '';
		try {
			protocol = await api<Protocol>('/study/protocol', {
				method: 'PUT',
				body: { ...protocol, phases: protocol.phases.map((p) => ({ ...p, end: p.end || null })) }
			});
			summary = await api<Summary>('/study/summary');
			message = 'Journal plan saved.';
		} catch (e) {
			error = (e as Error).message;
		}
	}

	async function saveEntry(event: SubmitEvent) {
		event.preventDefault();
		error = message = '';
		try {
			await api(`/study/entries/${day}`, {
				method: 'PUT',
				body: { ...entry, confounders: [...confounders, ...toList(otherConfounders)], answers }
			});
			summary = await api<Summary>('/study/summary');
			message = `Entry saved for ${day}.`;
		} catch (e) {
			error = (e as Error).message;
		}
	}

	function toggle(name: string) {
		confounders = confounders.includes(name) ? confounders.filter((c) => c !== name) : [...confounders, name];
	}

	async function erase() {
		if (!confirm('Erase the whole study journal, including the plan and every entry?')) return;
		await api('/study', { method: 'DELETE' });
		protocol = { title: 'My observation journal', clinician: '', questions: [], phases: [], notes: '' };
		await load();
		message = 'Your study journal has been erased.';
	}
</script>

<h1>Study journal</h1>
<p class="lede">
	An optional observation log for people following ketogenic metabolic therapy with their clinician.
	You record; it describes. It never recommends a diet or a dose.
</p>
{#if needsConsent}
	<Notice>Turn on "Study journal" in <a href="/privacy">Privacy</a> to use it.</Notice>
{:else}
	<div class="stack">
		{#if template}<Notice><span data-testid="study-notice">{template.notice}</span></Notice>{/if}
		{#if message}<Notice kind="ok"><span data-testid="study-message">{message}</span></Notice>{/if}
		{#if error}<Notice kind="error">{error}</Notice>{/if}

		<form class="card stack" onsubmit={saveEntry}>
			<h2>Today's entry</h2>
			<div class="field-row">
				<label>Day <input type="date" bind:value={day} max={session.me?.today} required /></label>
				<label>Mood: {entry.mood} <input type="range" min="1" max="10" bind:value={entry.mood} /></label>
				<label>Energy: {entry.energy} <input type="range" min="1" max="10" bind:value={entry.energy} /></label>
				<label>Sleep (hours) <input type="number" min="0" max="24" step="0.5" bind:value={entry.sleep_hours} /></label>
			</div>
			<label>Meals today <textarea bind:value={entry.meals}></textarea></label>
			{#each protocol.questions as q (q.id)}
				{#if q.kind === 'yesno'}
					<label class="check">
						<input type="checkbox" checked={answers[q.id] === true}
							onchange={(e) => (answers[q.id] = e.currentTarget.checked)} />
						{q.text}
					</label>
				{:else if q.kind === 'text'}
					<label>{q.text}
						<input value={answers[q.id] ?? ''} oninput={(e) => (answers[q.id] = e.currentTarget.value)} />
					</label>
				{:else}
					<label>{q.text}{q.kind === 'scale' ? ' (1 to 10)' : ''}
						<input type="number" step="any" min={q.kind === 'scale' ? 1 : 0} max={q.kind === 'scale' ? 10 : undefined}
							value={answers[q.id] ?? ''}
							oninput={(e) => (answers[q.id] = e.currentTarget.value === '' ? null : Number(e.currentTarget.value))} />
					</label>
				{/if}
			{/each}
			<fieldset>
				<legend>Anything else that could have affected today</legend>
				<div class="row">
					{#each template?.confounders ?? [] as c (c)}
						<label class="check small"><input type="checkbox" checked={confounders.includes(c)} onchange={() => toggle(c)} /> {c}</label>
					{/each}
				</div>
				<label class="small">Other <input bind:value={otherConfounders} placeholder="separate with commas" /></label>
			</fieldset>
			<label>Unwanted or adverse experiences, if any
				<textarea bind:value={entry.adverse}></textarea>
			</label>
			<p class="muted small">If something worries you, contact your clinician. This journal does not monitor or alert anyone.</p>
			<div><button>Save entry</button></div>
		</form>

		{#if summary}
			<section class="card stack">
				<h2>Your charts</h2>
				{#if summary.series.dates?.length}
					<div class="grid wide">
						{#each Object.entries(summary.measures) as [key, label] (key)}
							<Timeline title={label} dates={summary.series.dates} values={summary.series[key]} phases={protocol.phases} />
						{/each}
					</div>
				{:else}
					<p class="muted">No entries yet.</p>
				{/if}
				{#if summary.phases.length}
					<table data-testid="study-phases">
						<thead><tr><th>Phase</th><th>Days recorded</th><th>Measure</th><th>Typical value</th><th>Plausible range</th><th>Missing</th></tr></thead>
						<tbody>
							{#each summary.phases as p (p.name + p.start)}
								{#each Object.entries(summary.measures) as [key, label], i (key)}
									<tr>
										{#if i === 0}
											<td rowspan={Object.keys(summary.measures).length}>
												<strong>{p.name}</strong><br /><span class="muted small">{p.kind}, {p.start} to {p.end ?? 'today'}</span>
												<br /><span class="muted small">{p.confounder_days} days with other factors · {p.adverse_days} with adverse notes</span>
											</td>
											<td rowspan={Object.keys(summary.measures).length}>{p.entries} of {p.days}</td>
										{/if}
										<td>{label}</td>
										<td>{number(p.measures[key].median, 2)}</td>
										<td>{p.measures[key].low === null ? 'too few days' : `${number(p.measures[key].low, 2)} to ${number(p.measures[key].high, 2)}`}</td>
										<td>{p.measures[key].missing} of {p.measures[key].days} days</td>
									</tr>
								{/each}
							{/each}
						</tbody>
					</table>
					<p class="muted small">
						Phases are shown side by side for description only. Differences can come from many things
						and do not show that anything caused a change.
					</p>
				{/if}
			</section>
		{/if}

		<form class="card stack" onsubmit={saveProtocol}>
			<h2>Journal plan</h2>
			<p class="muted small">Enter what you and your clinician agreed. DriftGauge does not set or suggest any of it.</p>
			<div class="field-row">
				<label>Title <input bind:value={protocol.title} /></label>
				<label>Clinician (optional) <input bind:value={protocol.clinician} /></label>
			</div>
			<h3>Phases</h3>
			{#each protocol.phases as p, i (i)}
				<div class="field-row">
					<label>Name <input bind:value={p.name} required /></label>
					<label>Kind
						<select bind:value={p.kind}><option value="baseline">Baseline</option><option value="observation">Observation</option></select>
					</label>
					<label>Starts <input type="date" bind:value={p.start} required /></label>
					<label>Ends (optional) <input type="date" bind:value={p.end} /></label>
					<button type="button" class="quiet" onclick={() => protocol.phases.splice(i, 1)}>Remove</button>
				</div>
			{/each}
			<div><button type="button" class="quiet" onclick={() => protocol.phases.push({ name: protocol.phases.length ? 'Observation' : 'Baseline', kind: protocol.phases.length ? 'observation' : 'baseline', start: day, end: null })}>Add a phase</button></div>
			<h3>Daily questions</h3>
			{#each protocol.questions as q, i (i)}
				<div class="field-row">
					<label>Question <input bind:value={q.text} required /></label>
					<label>Answer type
						<select bind:value={q.kind}><option value="scale">Scale 1 to 10</option><option value="number">Number</option><option value="yesno">Yes or no</option><option value="text">Text</option></select>
					</label>
					<button type="button" class="quiet" onclick={() => protocol.questions.splice(i, 1)}>Remove</button>
				</div>
			{/each}
			<div class="row">
				<button type="button" class="quiet" onclick={() => protocol.questions.push({ id: `q${Date.now().toString(36)}`, text: '', kind: 'scale' })}>Add a question</button>
				{#if template && !protocol.questions.length}
					<button type="button" class="quiet" onclick={() => (protocol.questions = structuredClone($state.snapshot(template!.questions)))}>Use the predefined questions</button>
				{/if}
			</div>
			<div><button>Save plan</button></div>
		</form>

		<section class="card stack">
			<h2>Share or erase</h2>
			<p>Download a copy to give to your clinician yourself. It is never sent for you.</p>
			<div class="row">
				<button class="quiet" onclick={() => download('/study/export?format=csv', 'study-journal.csv')}>Download for clinician (CSV)</button>
				<button class="quiet" onclick={() => download('/study/export', 'study-journal.json')}>Download (JSON)</button>
				<button class="danger" onclick={erase}>Erase study journal</button>
			</div>
		</section>
	</div>
{/if}

<style>
	h3 {
		font-size: 0.95rem;
		margin: 0.25rem 0 0;
	}
	fieldset {
		border: 1px solid var(--line);
		border-radius: var(--radius);
		display: grid;
		gap: 0.5rem;
	}
	.wide {
		grid-template-columns: repeat(auto-fit, minmax(22rem, 1fr));
	}
	.field-row {
		align-items: end;
	}
</style>
