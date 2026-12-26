<script lang="ts">
	import { onMount } from 'svelte';
	import { api, ApiError } from '#lib/api';
	import Notice from '#lib/components/Notice.svelte';
	import { addDays, shortDate, toList } from '#lib/format';
	import { session } from '#lib/session.svelte';

	type Slot = 'breakfast' | 'lunch' | 'dinner' | 'snack';
	type Planned = { slot: Slot; name: string; ingredients: string[] };
	type Actual = { slot: Slot; name: string; as_planned: boolean };
	type Day = { date?: string; planned: Planned[]; actual: Actual[]; study_day: boolean; note: string };
	type Target = { label: string; value: string; provided_by: string };
	type Profile = { preferences: string[]; allergies: string[]; clinician_targets: Target[]; notes: string };
	type Item = { name: string; count: number; checked: boolean; allergy_match: string | null };
	type Grocery = { id: string; start: string; end: string; items: Item[] };
	type Comparison = { planned: number; as_planned: number; days_without_record: number; note: string; days: { date: string; planned: number; actual: number; as_planned: number; recorded: boolean }[] };
	const slots: Slot[] = ['breakfast', 'lunch', 'dinner', 'snack'];

	let day = $state(session.me?.today ?? '');
	let current = $state<Day>({ planned: [], actual: [], study_day: false, note: '' });
	let ingredientText = $state<string[]>([]);
	let profile = $state<Profile>({ preferences: [], allergies: [], clinician_targets: [], notes: '' });
	let preferences = $state('');
	let allergies = $state('');
	let lists = $state<Grocery[]>([]);
	let comparison = $state<Comparison | null>(null);
	let needsConsent = $state(false);
	let message = $state('');
	let error = $state('');

	async function loadDay() {
		const days = await api<Day[]>(`/meals/days?start=${day}&end=${day}`);
		current = days[0] ?? { planned: [], actual: [], study_day: false, note: '' };
		ingredientText = current.planned.map((p) => p.ingredients.join(', '));
	}
	async function loadRest() {
		[lists, comparison] = await Promise.all([
			api<Grocery[]>('/meals/grocery-lists'),
			api<Comparison>(`/meals/comparison?start=${addDays(day, -13)}&end=${day}`)
		]);
	}
	onMount(async () => {
		try {
			profile = await api<Profile>('/meals/profile');
			preferences = profile.preferences.join(', ');
			allergies = profile.allergies.join(', ');
			await loadDay();
			await loadRest();
		} catch (e) {
			if (e instanceof ApiError && e.status === 403) needsConsent = true;
			else error = (e as Error).message;
		}
	});

	async function run(action: () => Promise<void>, done: string) {
		error = message = '';
		try {
			await action();
			message = done;
		} catch (e) {
			error = (e as Error).message;
		}
	}

	const saveDay = (event: SubmitEvent) => {
		event.preventDefault();
		return run(async () => {
			const planned = current.planned.map((p, i) => ({ ...p, ingredients: toList(ingredientText[i] ?? '') }));
			await api(`/meals/days/${day}`, { method: 'PUT', body: { ...current, planned, date: undefined } });
			await loadDay();
			await loadRest();
		}, `Menu saved for ${shortDate(day)}.`);
	};

	const saveProfile = (event: SubmitEvent) => {
		event.preventDefault();
		return run(async () => {
			profile = await api<Profile>('/meals/profile', {
				method: 'PUT',
				body: { ...profile, preferences: toList(preferences), allergies: toList(allergies) }
			});
		}, 'Preferences saved.');
	};

	const makeList = () =>
		run(async () => {
			await api('/meals/grocery-lists', { body: { start: day, end: addDays(day, 6) } });
			await loadRest();
		}, 'Grocery list created from your planned meals.');

	async function saveList(list: Grocery) {
		await api(`/meals/grocery-lists/${list.id}`, { method: 'PUT', body: { items: list.items } });
	}
	async function removeList(id: string) {
		await api(`/meals/grocery-lists/${id}`, { method: 'DELETE' });
		await loadRest();
	}
	function ate(meal: Planned) {
		current.actual.push({ slot: meal.slot, name: meal.name, as_planned: true });
	}
	async function erase() {
		if (!confirm('Erase all menus, preferences and grocery lists?')) return;
		await api('/meals', { method: 'DELETE' });
		location.reload();
	}
</script>

<h1>Meal planner</h1>
<p class="lede">
	Plan your own menus, note what you actually ate and build a grocery list. DriftGauge does not
	recommend what to eat; any target shown is one you entered from your clinician.
</p>
{#if needsConsent}
	<Notice>Turn on "Meal planning" in <a href="/privacy">Privacy</a> to use it.</Notice>
{:else}
	<div class="stack">
		{#if message}<Notice kind="ok"><span data-testid="meals-message">{message}</span></Notice>{/if}
		{#if error}<Notice kind="error">{error}</Notice>{/if}
		{#if profile.clinician_targets.length}
			<Notice>
				<strong>Targets from your clinician:</strong>
				{#each profile.clinician_targets as t (t.label)}
					<span class="target">{t.label}: {t.value} (from {t.provided_by})</span>
				{/each}
			</Notice>
		{/if}

		<form class="card stack" onsubmit={saveDay}>
			<div class="row">
				<h2>Menu for</h2>
				<input type="date" bind:value={day} onchange={loadDay} aria-label="Day" style="width:auto" />
			</div>
			<h3>Planned</h3>
			{#each current.planned as meal, i (i)}
				<div class="field-row">
					<label>Meal
						<select bind:value={meal.slot}>{#each slots as s (s)}<option value={s}>{s}</option>{/each}</select>
					</label>
					<label>Dish <input bind:value={meal.name} required /></label>
					<label>Ingredients <input bind:value={ingredientText[i]} placeholder="separate with commas" /></label>
					<div class="row">
						<button type="button" class="quiet" onclick={() => ate(meal)}>Ate this</button>
						<button type="button" class="quiet" onclick={() => { current.planned.splice(i, 1); ingredientText.splice(i, 1); }}>Remove</button>
					</div>
				</div>
			{/each}
			<div><button type="button" class="quiet" onclick={() => { current.planned.push({ slot: 'dinner', name: '', ingredients: [] }); ingredientText.push(''); }}>Add a planned meal</button></div>
			<h3>Actually eaten</h3>
			{#each current.actual as meal, i (i)}
				<div class="field-row">
					<label>Meal
						<select bind:value={meal.slot}>{#each slots as s (s)}<option value={s}>{s}</option>{/each}</select>
					</label>
					<label>What you ate <input bind:value={meal.name} required /></label>
					<label class="check"><input type="checkbox" bind:checked={meal.as_planned} /> As planned</label>
					<button type="button" class="quiet" onclick={() => current.actual.splice(i, 1)}>Remove</button>
				</div>
			{/each}
			<div><button type="button" class="quiet" onclick={() => current.actual.push({ slot: 'dinner', name: '', as_planned: false })}>Add something you ate</button></div>
			<label class="check"><input type="checkbox" bind:checked={current.study_day} /> Link this day to my study journal</label>
			<div><button>Save menu</button></div>
		</form>

		{#if comparison}
			<section class="card stack">
				<h2>Planned and actual, last 14 days</h2>
				<p data-testid="meals-comparison">
					{comparison.as_planned} of {comparison.planned} planned meals were recorded as eaten as planned.
					{comparison.days_without_record} planned days have no record.
				</p>
				<p class="muted small">{comparison.note}</p>
			</section>
		{/if}

		<section class="card stack">
			<h2>Grocery lists</h2>
			<div><button onclick={makeList}>Build a list for the 7 days from {shortDate(day)}</button></div>
			{#each lists as list (list.id)}
				<article class="stack">
					<h3>{shortDate(list.start)} to {shortDate(list.end)}</h3>
					<ul class="grocery">
						{#each list.items as item (item.name)}
							<li>
								<label class="check">
									<input type="checkbox" bind:checked={item.checked} onchange={() => saveList(list)} />
									<span class={{ done: item.checked }}>{item.name}{item.count > 1 ? ` ×${item.count}` : ''}</span>
								</label>
								{#if item.allergy_match}<span class="warn">matches an allergy you listed: {item.allergy_match}</span>{/if}
							</li>
						{:else}
							<li class="muted">No ingredients in your planned meals for these days.</li>
						{/each}
					</ul>
					<div><button class="quiet" onclick={() => removeList(list.id)}>Delete list</button></div>
				</article>
			{/each}
		</section>

		<form class="card stack" onsubmit={saveProfile}>
			<h2>Preferences and allergies</h2>
			<div class="field-row">
				<label>Preferences <input bind:value={preferences} placeholder="separate with commas" /></label>
				<label>Allergies <input bind:value={allergies} placeholder="separate with commas" /></label>
			</div>
			<h3>Targets given by your clinician</h3>
			{#each profile.clinician_targets as t, i (i)}
				<div class="field-row">
					<label>Target <input bind:value={t.label} required /></label>
					<label>Value <input bind:value={t.value} required /></label>
					<label>Given by <input bind:value={t.provided_by} required /></label>
					<button type="button" class="quiet" onclick={() => profile.clinician_targets.splice(i, 1)}>Remove</button>
				</div>
			{/each}
			<div><button type="button" class="quiet" onclick={() => profile.clinician_targets.push({ label: '', value: '', provided_by: '' })}>Add a target from my clinician</button></div>
			<div class="row"><button>Save preferences</button><button type="button" class="danger" onclick={erase}>Erase meal data</button></div>
		</form>
	</div>
{/if}

<style>
	h3 {
		font-size: 0.95rem;
		margin: 0.25rem 0 0;
	}
	.row h2 {
		margin: 0;
	}
	.field-row {
		align-items: end;
	}
	.grocery {
		list-style: none;
		padding: 0;
		margin: 0;
		columns: 2 14rem;
	}
	.done {
		text-decoration: line-through;
		color: var(--muted);
	}
	.warn {
		color: var(--shift);
		font-size: 0.82rem;
		margin-left: 1.6rem;
	}
	.target {
		display: block;
	}
</style>
