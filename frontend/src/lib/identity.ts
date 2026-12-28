/**
 * Sign-in and profiles come from Epsilon ID (Clerk). DriftGauge has no login, password or
 * profile of its own: it only asks Epsilon ID for a short-lived session token and sends it
 * with each request. Nothing about check-ins, mood, memoir, study journal or meals is ever
 * written to the Epsilon ID profile or its metadata.
 */
import type { Clerk } from '@clerk/clerk-js';

export type IdentityConfig = {
	provider: 'epsilon-id';
	clerk_publishable_key: string | null;
	configured: boolean;
	demo: boolean;
};

let clerk: Clerk | null = null;
let loading: Promise<IdentityConfig> | null = null;

async function start(): Promise<IdentityConfig> {
	const response = await fetch('/api/v1/auth/config');
	const config = (await response.json()) as IdentityConfig;
	if (config.configured && config.clerk_publishable_key) {
		const { Clerk } = await import('@clerk/clerk-js');
		const instance = new Clerk(config.clerk_publishable_key);
		await instance.load();
		clerk = instance;
	}
	return config;
}

export function loadIdentity(): Promise<IdentityConfig> {
	loading ??= start();
	return loading;
}

/** A fresh session token, or null when nobody is signed in with Epsilon ID. */
export async function sessionToken(): Promise<string | null> {
	if (!loading) return null;
	await loading.catch(() => null);
	return (await clerk?.session?.getToken()) ?? null;
}

export const signedInWithEpsilonId = () => Boolean(clerk?.user);

type Mount = (node: HTMLDivElement) => () => void;

export const signInForm: Mount = (node) => {
	clerk?.mountSignIn(node, { fallbackRedirectUrl: '/', signUpFallbackRedirectUrl: '/privacy' });
	return () => clerk?.unmountSignIn(node);
};

export const userButton: Mount = (node) => {
	clerk?.mountUserButton(node);
	return () => clerk?.unmountUserButton(node);
};

/** View and edit the identity profile (name, email, security). Held by Epsilon ID. */
export const userProfile: Mount = (node) => {
	clerk?.mountUserProfile(node);
	return () => clerk?.unmountUserProfile(node);
};

export async function signOutOfEpsilonId(): Promise<void> {
	await clerk?.signOut();
}
