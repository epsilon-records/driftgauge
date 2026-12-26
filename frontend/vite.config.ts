import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

// Epsilon ID (Clerk) runs its sign-in from the instance's own address, so the page has to be
// allowed to reach it. Set DRIFTGAUGE_CLERK_FRONTEND_API (for example https://clerk.example.com)
// at build time; without it the page may talk to itself only, which is all the demo needs.
const clerk = process.env.DRIFTGAUGE_CLERK_FRONTEND_API?.replace(/\/$/, '');
type Source = string;
const sources = (own: Source[], withClerk: Source[]): Source[] =>
	clerk ? [...own, ...withClerk] : own;
const challenge: Source = 'https://challenges.cloudflare.com';
const csp = {
	'default-src': ['self'] as Source[],
	'script-src': sources(['self'], [clerk as Source, challenge, 'https://*.protect.clerk.com']),
	'style-src': ['self', 'unsafe-inline'] as Source[],
	'img-src': sources(['self', 'data:'], ['https://img.clerk.com']),
	'connect-src': sources(['self'], [clerk as Source, 'https://*.protect.clerk.com']),
	'worker-src': sources(['self'], ['blob:']),
	'frame-src': sources(['self'], [challenge, 'https://*.protect.clerk.com'])
};

export default defineConfig({
	plugins: [
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},

			// A static single-page app: nginx serves it and proxies /api to the API service.
			adapter: adapter({ fallback: 'index.html' }),
			// The page may only run its own scripts. SvelteKit adds the hash of its start-up script.
			// Sources are checked above; the cast only widens the Clerk address to the kit's type.
			csp: { mode: 'hash', directives: csp as never }
		})
	],
	resolve: { alias: { '#lib': fileURLToPath(new URL('./src/lib', import.meta.url)) } },
	server: {
		proxy: { '/api': process.env.DRIFTGAUGE_API ?? 'http://127.0.0.1:8000' }
	}
});
