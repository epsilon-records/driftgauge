import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/svelte';
import { afterEach } from 'vitest';

// Remove each rendered component before the next test.
afterEach(() => cleanup());
