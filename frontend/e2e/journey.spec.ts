import { expect, test, type Page } from '@playwright/test';

// Synthetic data only, and no real accounts: each run starts its own empty private demo
// account and erases it at the end. Epsilon ID sign-in needs real keys and is tested apart.
async function startPrivateDemo(page: Page) {
	await page.goto('/login');
	await page.getByTestId('open-fresh-demo').click();
	await page.waitForURL(/\/privacy/);
}

async function allow(page: Page, purpose: string) {
	await page.goto('/privacy');
	const button = page.getByTestId(`consent-${purpose}`);
	await expect(button).toBeVisible();
	if ((await button.getAttribute('aria-pressed')) !== 'true') await button.click();
	await expect(button).toHaveAttribute('aria-pressed', 'true');
}

test('import, check-in, explained alert, report and deletion', async ({ page }) => {
	await startPrivateDemo(page);
	await expect(page.getByTestId('demo-banner')).toBeVisible();

	// Nothing is collected before consent.
	const early = await page.request.put('/api/v1/checkins/2026-01-01', {
		data: { mood: 5 },
		headers: { 'X-DriftGauge-CSRF': '1' }
	});
	expect(early.status()).toBe(403);

	await allow(page, 'activity_import');
	await allow(page, 'checkins');

	// Import the synthetic sample export, the way a person would: download, then upload.
	await page.goto('/import');
	const sample = await page.request.get('/api/v1/demo/sample-export');
	expect(sample.ok()).toBeTruthy();
	await page.locator('input[type=file]').setInputFiles({
		name: 'synthetic-export.json',
		mimeType: 'application/json',
		buffer: await sample.body()
	});
	await page.getByRole('button', { name: 'Import', exact: true }).click();
	await expect(page.getByTestId('import-result')).toContainText(/Imported \d{3,} posts/);
	await expect(page.getByTestId('import-result')).toContainText(/written by other people/);

	// A daily check-in.
	await page.goto('/checkin');
	await page.getByLabel(/Sleep/).fill('5');
	await page.getByLabel(/Private note/).fill('Synthetic note for the browser test.');
	await page.getByRole('button', { name: 'Save check-in' }).click();
	await expect(page.getByRole('button', { name: /Delete check-in for/ }).first()).toBeVisible();

	// The dashboard explains the alert and does not diagnose.
	await page.goto('/');
	await expect(page.getByTestId('overview')).toBeVisible();
	const alert = page.getByTestId('alert');
	await expect(alert).toBeVisible();
	await expect(alert).toContainText(/tentative/i);
	await expect(alert.getByRole('link', { name: /what else could explain it/ })).toBeVisible();
	// Every signal carries its own explanation and other possible causes.
	const cards = page.locator('article.signal');
	await expect(cards).toHaveCount(12);
	await expect(page.getByText('Other explanations to consider first.')).toHaveCount(12);
	await expect(page.getByText(/does not diagnose/i).first()).toBeVisible();

	// The person downloads their own report.
	await page.goto('/report');
	const download = page.waitForEvent('download');
	await page.getByRole('button', { name: /Download report/ }).click();
	expect((await download).suggestedFilename()).toMatch(/\.html$/);
	await expect(page.getByTestId('report-done')).toBeVisible();

	// Deletion, then the account no longer exists.
	await page.goto('/privacy');
	await page.getByLabel(/Type DELETE to confirm/).fill('DELETE');
	page.once('dialog', (dialog) => dialog.accept()); // the "are you sure?" question
	await page.getByRole('button', { name: 'Delete my account and data' }).click();
	await page.waitForURL(/\/login/);
	expect((await page.request.get('/api/v1/auth/me')).status()).toBe(401);
	await page.goto('/');
	await expect(page).toHaveURL(/\/login/);
	// There is no DriftGauge password form anywhere: sign-in is Epsilon ID only.
	await expect(page.locator('input[type=password]')).toHaveCount(0);
});

test('memoir, study journal and meal planner with the seeded demo account @responsive', async ({ page }) => {
	await page.goto('/login');
	await page.getByTestId('open-demo').click();
	await expect(page.getByTestId('overview')).toBeVisible();

	// No sideways scrolling at this screen size.
	const overflow = await page.evaluate(
		() => document.documentElement.scrollWidth - document.documentElement.clientWidth
	);
	expect(overflow).toBeLessThanOrEqual(1);

	for (const path of ['/memoir', '/study', '/meals', '/summaries', '/alerts']) {
		await page.goto(path);
		await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
		await expect(page.getByRole('alert')).toHaveCount(0);
	}
	await page.goto('/study');
	await expect(page.getByTestId('study-notice')).toBeVisible();
	await page.goto('/meals');
	await expect(page.getByTestId('meals-comparison')).toBeVisible();
});
