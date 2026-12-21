import assert from 'node:assert/strict';
import { test } from 'node:test';
import { plural, relativeTime } from './format';

test('plural', () => {
  assert.equal(plural(1, 'state'), '1 state');
  assert.equal(plural(3, 'state'), '3 states');
});

test('relativeTime', () => {
  const now = Date.parse('2026-06-10T12:00:00Z');
  const ago = (ms: number) => new Date(now - ms).toISOString();
  assert.equal(relativeTime(null, now), '');
  assert.equal(relativeTime(ago(10_000), now), 'just now');
  assert.equal(relativeTime(ago(5 * 60_000), now), '5 min ago');
  assert.equal(relativeTime(ago(3 * 3_600_000), now), '3 hours ago');
  assert.equal(relativeTime(ago(26 * 3_600_000), now), 'yesterday');
  assert.equal(relativeTime(ago(3 * 86_400_000), now), '3 days ago');
  assert.match(relativeTime(ago(40 * 86_400_000), now), /May/);
});
