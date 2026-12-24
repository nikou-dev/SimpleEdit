// Runs the edits that compare.py sends and prints what they lead to.
import { readFileSync } from 'node:fs';
import { Cuts } from '../src/cuts.ts';

type Step = [string, ...number[]];
const runs: { duration: number; steps: Step[] }[] = JSON.parse(readFileSync(0, 'utf8'));

console.log(JSON.stringify(runs.map(({ duration, steps }) => {
  const cuts = new Cuts(duration);
  return steps.map(([name, a, b, c]) => {
    let result: number | null = null;
    if (name === 'split') cuts.apply(() => cuts.split(a));
    if (name === 'toggle') cuts.apply(() => cuts.toggle(a, b));
    if (name === 'trim') cuts.apply(() => cuts.trim(a, b > 0));
    if (name === 'merge') cuts.apply(() => cuts.merge(a, b, c));
    if (name === 'undo') cuts.undo();
    if (name === 'redo') cuts.redo();
    if (name === 'hide') cuts.hide = !cuts.hide;
    if (name === 'move') {
      const count = cuts.visible().length;
      cuts.apply(() => cuts.move(a % count, b % count));
    }
    if (name === 'edge') {
      const kept = cuts.clips.flatMap((clip, i) => (clip.keep ? [i] : []));
      if (kept.length) cuts.apply(() => { result = cuts.moveEdge(kept[a % kept.length], b > 0, c); });
    }
    return [cuts.clips.map(({ ranges, keep }) => [ranges, keep]), cuts.kept(), cuts.total(), result,
      cuts.time(a ?? 0), cuts.pos(a ?? 0), cuts.previousClip(a ?? 0, b ?? 0), cuts.nextClip(a ?? 0),
      cuts.playOn(a ?? 0, (a ?? 0) + 40)];
  });
})));
