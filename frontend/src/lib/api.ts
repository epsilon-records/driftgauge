/**
 * Client for the versioned DriftGauge API. Requests carry the person's Epsilon ID session
 * token; the keyless synthetic demo uses an HttpOnly cookie instead.
 */
import { sessionToken } from './identity';

const BASE = '/api/v1';

export class ApiError extends Error {
	constructor(
		public status: number,
		message: string
	) {
		super(message);
	}
}

function detail(body: unknown, status: number): string {
	const d = (body as { detail?: unknown })?.detail;
	if (typeof d === 'string') return d;
	if (Array.isArray(d) && d[0]?.msg) return String(d[0].msg).replace(/^Value error, /, '');
	return status >= 500 ? 'Something went wrong on our side.' : 'That did not work.';
}

export async function api<T = unknown>(
	path: string,
	options: { method?: string; body?: unknown; form?: FormData } = {}
): Promise<T> {
	const headers: Record<string, string> = { 'X-DriftGauge-CSRF': '1' };
	const token = await sessionToken();
	if (token) headers.Authorization = `Bearer ${token}`;
	let body: BodyInit | undefined;
	if (options.form) body = options.form;
	else if (options.body !== undefined) {
		headers['Content-Type'] = 'application/json';
		body = JSON.stringify(options.body);
	}
	const response = await fetch(BASE + path, {
		method: options.method ?? (body ? 'POST' : 'GET'),
		headers,
		body,
		credentials: 'same-origin'
	});
	if (response.status === 204) return undefined as T;
	const type = response.headers.get('content-type') ?? '';
	const parsed = type.includes('json') ? await response.json() : await response.text();
	if (!response.ok) throw new ApiError(response.status, detail(parsed, response.status));
	return parsed as T;
}

/** Save a file the person asked for. Nothing is sent anywhere else. */
export async function download(path: string, filename: string): Promise<void> {
	const token = await sessionToken();
	const response = await fetch(BASE + path, {
		credentials: 'same-origin',
		headers: token ? { Authorization: `Bearer ${token}` } : {}
	});
	if (!response.ok) throw new ApiError(response.status, 'The download failed.');
	const url = URL.createObjectURL(await response.blob());
	const link = Object.assign(document.createElement('a'), { href: url, download: filename });
	document.body.append(link);
	link.click();
	link.remove();
	URL.revokeObjectURL(url);
}

export type Me = { timezone: string; demo: boolean; demo_mode: boolean; today: string };
export type Consent = {
	purpose: string;
	title: string;
	description: string;
	granted: boolean;
	granted_at: string | null;
};
export type Signal = {
	key: string;
	label: string;
	unit: string;
	source: string;
	measures: string;
	alternatives: string[];
	status: 'assessed' | 'insufficient_data';
	summary: string;
	confidence?: string;
	direction: 'higher' | 'lower' | 'usual' | null;
	flagged: boolean;
	persistent: boolean;
	effect: number | null;
	recent_median: number | null;
	baseline_median: number | null;
};
export type Band = { median: number; low: number; high: number };
export type Correlation = {
	label: string;
	x_label: string;
	y_label: string;
	n: number;
	rho: number | null;
	low: number | null;
	high: number | null;
	reason: string | null;
	points: [number, number][];
};
export type Alert = {
	id: string;
	as_of: string;
	acknowledged: boolean;
	headline: string;
	pattern_text: string;
	self_report: string;
	signals: Signal[];
	disclaimer: string;
	drift_index: number;
};
export type Drift = {
	index: number | null;
	low: number | null;
	high: number | null;
	level: 'not_enough_data' | 'usual' | 'some_movement' | 'notable_shift';
	assessed: number;
	total_signals: number;
	pattern: string;
	pattern_text: string;
	self_report: string;
};
export type Dashboard = {
	as_of: string;
	demo: boolean;
	data: { posts: number; checkins: number; covered_until: string | null };
	drift: Drift;
	signals: Signal[];
	timeline: {
		dates: string[];
		series: Record<string, (number | null)[]>;
		baseline: Record<string, Band>;
	};
	heatmap: { recent: number[][]; usual: number[][] };
	correlations: Correlation[];
	correlation_note: string;
	alert: Alert | null;
	disclaimer: string;
};
export type Checkin = {
	date: string;
	mood: number | null;
	energy: number | null;
	sleep_hours: number | null;
	activity_minutes: number | null;
	note: string | null;
};
