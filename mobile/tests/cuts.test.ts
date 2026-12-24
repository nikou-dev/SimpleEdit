// The checks of modules/tests/test_simpleedit.py that also apply to the phone app.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Cuts } from '../src/cuts.ts';
import { label, rulerStep, targetName, timecode } from '../src/format.ts';

const clips = (cuts: Cuts) => cuts.clips.map(({ ranges, keep }) =>
  (ranges.length === 1 ? [...ranges[0], keep] : [ranges, keep]));

function cutAt(duration: number, positions: number[], removed: number[] = []) {
  const cuts = new Cuts(duration);
  positions.forEach((pos) => cuts.split(pos));
  if (removed.length) cuts.toggle(...removed);
  return cuts;
}

function dragged(cuts: Cuts, index: number, right: boolean, by: number) {
  cuts.moveEdge(index, right, by);
  return clips(cuts);
}

test('split, remove and trim', () => {
  const cuts = cutAt(10000, [3000, 3000, 6000]); // splitting on an existing edge does nothing
  assert.equal(cuts.clips.length, 3);
  assert.deepEqual(cuts.kept(), [[0, 10000]]);
  cuts.toggle(3000);
  assert.deepEqual(cuts.kept(), [[0, 3000], [6000, 10000]]);
  cuts.trim(1000, true);
  cuts.trim(9000, false);
  assert.deepEqual(cuts.kept(), [[1000, 3000], [6000, 9000]]);
});

test('undo and redo', () => {
  const cuts = new Cuts(10000);
  cuts.undo();
  cuts.apply(() => cuts.split(4000));
  cuts.apply(() => cuts.split(4000)); // changes nothing, so it is not an undo step
  cuts.apply(() => cuts.toggle(5000));
  cuts.undo();
  assert.equal(cuts.clips.length, 2);
  cuts.undo();
  assert.equal(cuts.clips.length, 1);
  cuts.redo();
  cuts.redo();
  cuts.redo();
  assert.deepEqual(cuts.kept(), [[0, 4000]]);
  cuts.undo();
  cuts.apply(() => cuts.trim(2000, true)); // a new edit drops the redo steps
  cuts.redo();
  assert.deepEqual(cuts.kept(), [[2000, 10000]]);
});

test('dragging the sides', () => {
  const gap = () => cutAt(9000, [3000, 4000, 6000], [3000, 4000]);
  assert.deepEqual(dragged(new Cuts(9000), 0, true, -9000), [[0, 100, true], [100, 9000, false]]);
  assert.deepEqual(dragged(gap(), 0, true, 5000), [[0, 6000, true], [6000, 9000, true]]);
  assert.deepEqual(dragged(gap(), 3, false, -2500), [[0, 3000, true], [3000, 3500, false], [3500, 9000, true]]);
});

test('rearranging, merging and playing on', () => {
  const order = cutAt(9000, [3000, 6000]);
  order.move(2, 0);
  assert.deepEqual(order.kept(), [[6000, 9000], [0, 6000]]);
  assert.equal(order.playOn(8950, 9000), 0);
  assert.equal(order.playOn(5950, 6020), null);
  const merged = cutAt(9000, [3000, 6000], [3000]);
  merged.merge(6000, 3000, 0);
  assert.deepEqual(clips(merged), [[[[0, 3000], [6000, 9000]], true], [3000, 6000, false]]);
});

test('labels and names', () => {
  assert.deepEqual([200, 40, 1000 / 3600, 0.0001].map((scale) => rulerStep(scale)[0]), [1, 2, 300, 21600]);
  assert.deepEqual([0, 7, 65, 3605].map(label), ['0:00', '0:07', '1:05', '1:00:05']);
  assert.equal(timecode(83456), '01:23.456');
  assert.equal(targetName('Clip', 'clip', false), 'Clip_edit');
  assert.equal(targetName('Clip.mp4', 'clip', true), 'Clip');
  assert.equal(targetName('other. ', 'clip', false), 'other');
  for (const name of ['', '  ', 'a/b', '.hidden']) assert.equal(targetName(name, 'clip', false), null);
});
