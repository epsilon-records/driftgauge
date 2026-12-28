import { defineConfig, devices } from '@playwright/test';

// Runs against the Docker demo. Start it first: `docker compose up --build`.
export default defineConfig({
	testDir: 'e2e',
	timeout: 180_000,
	expect: { timeout: 30_000 },
	retries: 0,
	reporter: [['list']],
	use: {
		baseURL: process.env.DRIFTGAUGE_URL ?? 'http://127.0.0.1:8080',
		trace: 'retain-on-failure'
	},
	projects: [
		{ name: 'desktop', use: { ...devices['Desktop Chrome'] } },
		{ name: 'phone', use: { ...devices['Pixel 7'] }, grep: /@responsive/ }
	]
});
