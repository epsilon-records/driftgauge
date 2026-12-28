/** Small, dependency-free helpers for the SVG charts. */

export function scale(domain: [number, number], range: [number, number]) {
	const [d0, d1] = domain;
	const [r0, r1] = range;
	const span = d1 - d0 || 1;
	return (value: number) => r0 + ((value - d0) / span) * (r1 - r0);
}

/** Smallest and largest value, padded, ignoring missing days. */
export function extent(values: (number | null)[], extra: number[] = []): [number, number] {
	const present = [...values.filter((v): v is number => v !== null), ...extra];
	if (!present.length) return [0, 1];
	const low = Math.min(...present);
	const high = Math.max(...present);
	const pad = (high - low) * 0.1 || 1;
	return [low - pad, high + pad];
}

/**
 * Line path that breaks at missing days instead of joining across them,
 * so a gap in the data stays visible as a gap in the line.
 */
export function gapPath(
	values: (number | null)[],
	x: (index: number) => number,
	y: (value: number) => number
): string {
	let path = '';
	let pen = false;
	values.forEach((value, index) => {
		if (value === null) {
			pen = false;
			return;
		}
		path += `${pen ? 'L' : 'M'}${x(index).toFixed(1)},${y(value).toFixed(1)}`;
		pen = true;
	});
	return path;
}

export function missingCount(values: (number | null)[]): number {
	return values.filter((v) => v === null).length;
}

/** Point on a half circle gauge: 0 is far left, 100 is far right. */
export function gaugePoint(value: number, cx: number, cy: number, r: number): [number, number] {
	const angle = Math.PI * (1 - Math.min(Math.max(value, 0), 100) / 100);
	return [cx + r * Math.cos(angle), cy - r * Math.sin(angle)];
}

export function gaugeArc(from: number, to: number, cx: number, cy: number, r: number): string {
	const [x0, y0] = gaugePoint(from, cx, cy, r);
	const [x1, y1] = gaugePoint(to, cx, cy, r);
	return `M${x0.toFixed(1)},${y0.toFixed(1)}A${r},${r} 0 0 1 ${x1.toFixed(1)},${y1.toFixed(1)}`;
}
