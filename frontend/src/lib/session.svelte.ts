import { api, type Me } from './api';

export const session = $state<{ me: Me | null; ready: boolean }>({ me: null, ready: false });

export async function refresh(): Promise<Me | null> {
	try {
		session.me = await api<Me>('/auth/me');
	} catch {
		session.me = null;
	}
	session.ready = true;
	return session.me;
}
