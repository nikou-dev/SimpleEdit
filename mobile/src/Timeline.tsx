import * as Haptics from 'expo-haptics';
import { type ComponentRef, memo, useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react';
import { Animated, type GestureResponderEvent, Image, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { type Clip, type Cuts, lengthOf } from './cuts.ts';
import type { Editor } from './editor.ts';
import { label, rulerStep } from './format.ts';
import { useSignal } from './signal.ts';
import { type Theme, useTheme } from './theme.ts';

const SIDE = 24; // space next to the timeline when all of it is on the screen
const CLOSEST = 0.4; // pixels per ms when zoomed in all the way
const SLOP = 6; // pixels a finger may move and still tap
const HOLD = 350; // ms until a clip is picked up
const SNAP = 8; // pixels from the playhead where a dragged side jumps to it
const GRAB_OUTSIDE = 20; // pixels around the side of a clip where it can be dragged
const GRAB_INSIDE = 24;
const PUSH_ZONE = 30; // pixels from the edge of the screen where a dragged side keeps moving on
const PUSH = 5; // pixels it then moves per step
const BAR = 3; // pixels per line of the waveform
const HANDLE = 12;

type Sizes = { ruler: number; track: number; wave: number };
export const PORTRAIT: Sizes = { ruler: 30, track: 60, wave: 38 };
export const LANDSCAPE: Sizes = { ruler: 24, track: 44, wave: 28 };

type EdgeDrag = {
  index: number; // of the clip
  right: boolean;
  scale: number;
  left: number; // of the timeline when the drag started
  total: number;
  before: Clip[];
  snap: number | null; // how far the side has to move to end up at the playhead
  by: number | null; // null until it really moved
  pos: number; // the position to show meanwhile
};

type Moving = { clip: Clip; from: number; to: number; x: number; row: number; pitch: number };

type Touch = {
  mode: 'wait' | 'scroll' | 'edge' | 'move' | 'pinch' | 'done';
  x: number;
  time: number; // at the playhead when the finger went down
  onRuler: boolean;
  hold: ReturnType<typeof setTimeout> | null;
  trail: { x: number; at: number }[]; // to know the speed at the end
  pinch?: { distance: number; scale: number };
};

/**
 * The playhead stays in the middle and the clips move under it. Dragging goes through the video, pinching zooms,
 * the sides of the current clip can be dragged, and holding a clip picks it up to put it somewhere else.
 */
export function Timeline({ editor, width, sizes }: { editor: Editor; width: number; sizes: Sizes }) {
  useSignal(editor.changes);
  const { cuts, info } = editor;
  const height = sizes.ruler + sizes.track + (info?.audioTracks ? sizes.wave : 0) + 6;
  const theme = useTheme();
  if (!cuts || !info || width <= 0) return <View style={{ height, backgroundColor: theme.back }} />;
  // A new key for every video, so that the zoom starts over.
  return <OpenTimeline key={editor.uri} {...{ editor, cuts, width, sizes, height }} aspect={info.width / info.height}
    waves={!!info.audioTracks} />;
}

type OpenProps = {
  editor: Editor; cuts: Cuts; width: number; sizes: Sizes; height: number; aspect: number; waves: boolean;
};

function OpenTimeline({ editor, cuts, width, sizes, height, aspect, waves }: OpenProps) {
  const theme = useTheme();
  const [, render] = useReducer((count: number) => count + 1, 0);
  const box = useRef<ComponentRef<typeof View>>(null);
  const pageX = useRef(0);
  const touch = useRef<Touch | null>(null);
  const edge = useRef<EdgeDrag | null>(null);
  const moving = useRef<Moving | null>(null);
  const pusher = useRef<ReturnType<typeof setInterval> | null>(null);
  const fling = useRef<number | null>(null);
  const [zoom, setZoom] = useState<number | null>(null); // pixels per ms, or null to fit everything

  const fitting = (width - 2 * SIDE) / cuts.total();
  const furthest = Math.min(fitting, CLOSEST);
  const scale = edge.current?.scale ?? Math.max(furthest, Math.min(zoom ?? furthest, CLOSEST));
  const middle = width / 2;

  const leftNow = () => {
    const drag = edge.current;
    if (!drag) return middle - cuts.time(editor.pos) * scale;
    // With clips hidden, a dragged left side pulls along what is before it.
    return drag.left + (drag.right ? 0 : Math.max(0, drag.total - cuts.total()) * scale);
  };
  // While playing and scrolling, this changes without rendering.
  const [shift] = useState(() => new Animated.Value(leftNow()));
  // Only what is around the screen gets drawn. This is which half of a screen it starts at.
  const [anchor, setAnchor] = useState(() => Math.round(-leftNow() / middle));

  const place = () => {
    const now = leftNow();
    shift.setValue(now);
    setAnchor(Math.round(-now / middle));
  };
  const placeLatest = useRef(place);
  placeLatest.current = place;
  useEffect(() => editor.moves.listen(() => placeLatest.current()), [editor]);
  useEffect(() => placeLatest.current());
  useEffect(() => () => {
    stopFling();
    if (pusher.current) clearInterval(pusher.current);
    if (touch.current?.hold) clearTimeout(touch.current.hold);
    if (edge.current) cuts.clips = edge.current.before;
  }, []);

  const from = (anchor - 1.5) * middle;
  const to = (anchor + 3.5) * middle;
  const pictureWidth = Math.max(20, sizes.track * aspect);
  const spans = cuts.spans();
  const targets = edge.current ? [] : editor.targets();
  const highlighted = new Set(edge.current ? [cuts.clips[edgeIndex(cuts, edge.current)]] : targets.map((pos) => cuts.at(pos)));

  // Load the frames that are missing here, once zooming and scrolling pause for a moment.
  const layoutKey = `${anchor} ${scale} ${pictureWidth} ${cuts.hide} ${cuts.undos.length} ${cuts.redos.length}`;
  useEffect(() => {
    const timer = setTimeout(() => {
      if (edge.current) return;
      editor.thumbnails.load(spans.flatMap(({ start, clip }) => partsOf(clip, start * scale, scale)
        .flatMap((part) => slots(part, scale, pictureWidth, from, to, cuts.duration).map(({ pos }) => pos))));
    }, 150);
    return () => clearTimeout(timer);
  }, [layoutKey]);

  // Touches

  const timeAt = (x: number) => Math.max(0, Math.min(Math.round((x - leftNow()) / scale), cuts.total() - 1));
  const scrub = (time: number) => {
    editor.pause();
    editor.go(cuts.pos(Math.max(0, Math.min(Math.round(time), cuts.total() - 1))));
  };

  function stopFling() {
    if (fling.current !== null) cancelAnimationFrame(fling.current);
    fling.current = null;
  }

  const startFling = (speed: number) => { // in ms of video per ms
    let time = cuts.time(editor.pos);
    let before = Date.now();
    const step = () => {
      const now = Date.now();
      const passed = Math.min(now - before, 50);
      before = now;
      time += speed * passed;
      speed *= 0.996 ** passed;
      const over = time < 0 || time > cuts.total() - 1;
      scrub(time);
      fling.current = !over && Math.abs(speed) * scale > 0.02 ? requestAnimationFrame(step) : null;
    };
    fling.current = requestAnimationFrame(step);
  };

  /** The side of a highlighted clip close to x. */
  const edgeAt = (x: number) => {
    const found: { distance: number; index: number; right: boolean }[] = [];
    const now = leftNow();
    for (const { start, end, clip } of spans) {
      if (!clip.keep || !highlighted.has(clip)) continue;
      for (const right of [false, true]) {
        const inside = (x - now - (right ? end : start) * scale) * (right ? -1 : 1);
        if (-GRAB_OUTSIDE <= inside && inside <= Math.min(GRAB_INSIDE, (end - start) * scale / 3)) {
          found.push({ distance: Math.abs(inside), index: cuts.clips.indexOf(clip), right });
        }
      }
    }
    return found.sort((a, b) => a.distance - b.distance)[0] ?? null;
  };

  const startEdge = (index: number, right: boolean) => {
    const { ranges } = cuts.clips[index];
    edge.current = {
      index, right, scale, left: leftNow(), total: cuts.total(), before: cuts.clips, by: null,
      snap: distanceToPlayhead(cuts, editor.pos, index, right, scale),
      pos: right ? ranges[ranges.length - 1][1] - 1 : ranges[0][0],
    };
    editor.pause();
  };

  const dragEdge = (x: number) => {
    const drag = edge.current!;
    let by = Math.round((x - touch.current!.x) / drag.scale);
    if (drag.snap !== null && Math.abs(by - drag.snap) * drag.scale <= SNAP) {
      if (drag.by !== drag.snap) void Haptics.selectionAsync();
      by = drag.snap;
    }
    drag.by = by;
    cuts.clips = [...drag.before];
    const side = cuts.moveEdge(drag.index, drag.right, by);
    drag.pos = drag.right ? side - 1 : side;
    editor.peek(drag.pos);
    render();
  };

  /** Keep the side moving while the finger can't go further. */
  const pushEdge = (x: number) => {
    if (pusher.current) clearInterval(pusher.current);
    pusher.current = null;
    const push = x < PUSH_ZONE ? -PUSH : x > width - PUSH_ZONE ? PUSH : 0;
    if (!push) return;
    pusher.current = setInterval(() => {
      const drag = edge.current;
      if (!drag || !touch.current) return;
      const before = drag.pos;
      touch.current.x -= push;
      drag.left -= push; // the clips go the other way, so that the side stays under the finger
      dragEdge(x);
      if (drag.pos === before && drag.by !== drag.snap) { // there is no more video
        touch.current.x += push;
        drag.left += push;
      }
    }, 16);
  };

  const dropEdge = (canceled: boolean) => {
    if (pusher.current) clearInterval(pusher.current);
    pusher.current = null;
    const drag = edge.current!;
    edge.current = null;
    cuts.clips = drag.before;
    editor.go(editor.pos); // back from the preview of the side
    if (!canceled && drag.by !== null) editor.edit((all) => all.moveEdge(drag.index, drag.right, drag.by!));
    render();
  };

  const pickUp = (x: number) => {
    const visible = cuts.visible();
    const from = visible.indexOf(cuts.at(cuts.pos(timeAt(x))));
    const room = width - 2 * SIDE;
    const pitch = Math.min(sizes.track + 6, room / visible.length);
    // The squares gather around the finger, as far as they fit.
    const row = Math.max(SIDE, Math.min(x - (from + 0.5) * pitch, SIDE + room - visible.length * pitch));
    moving.current = { clip: visible[from], from, to: from, x, row, pitch };
    touch.current!.mode = 'move';
    editor.pause();
    void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
    render();
  };

  const carry = (x: number) => {
    const carried = moving.current!;
    carried.x = x;
    if (carried.to !== carried.from || Math.abs(x - touch.current!.x) > carried.pitch / 2) {
      const count = cuts.visible().length;
      const next = Math.max(0, Math.min(Math.floor((x - carried.row) / carried.pitch), count - 1));
      if (next !== carried.to) void Haptics.selectionAsync();
      carried.to = next;
    }
    render();
  };

  const drop = (canceled: boolean) => {
    const carried = moving.current!;
    moving.current = null;
    if (!canceled) editor.edit((all) => all.move(carried.from, carried.to));
    render();
  };

  const fingers = (event: GestureResponderEvent) =>
    [...event.nativeEvent.touches].map((finger) => finger.pageX - pageX.current);
  const xOf = (event: GestureResponderEvent) => event.nativeEvent.pageX - pageX.current;

  const press = (event: GestureResponderEvent) => {
    stopFling();
    const x = xOf(event);
    const onRuler = event.nativeEvent.locationY < sizes.ruler;
    touch.current = {
      mode: 'wait', x, time: cuts.time(editor.pos), onRuler, hold: null, trail: [{ x, at: Date.now() }],
    };
    const side = onRuler || editor.selecting ? null : edgeAt(x);
    if (side) {
      startEdge(side.index, side.right);
      touch.current.mode = 'edge';
    } else if (!onRuler && cuts.visible().length > 1 && x >= leftNow() && x < leftNow() + cuts.total() * scale) {
      touch.current.hold = setTimeout(() => pickUp(x), HOLD);
    }
  };

  const startPinch = (now: Touch, distance: number) => {
    if (now.hold) clearTimeout(now.hold);
    if (now.mode === 'edge') {
      if (edge.current!.by !== null) return; // busy with something else
      edge.current = null;
    }
    now.mode = 'pinch';
    now.pinch = { distance, scale };
  };

  const slide = (event: GestureResponderEvent) => {
    const now = touch.current;
    if (!now) return;
    const all = fingers(event);
    if (all.length > 1 && now.mode !== 'move') {
      const distance = Math.max(20, Math.abs(all[0] - all[1]));
      if (now.mode !== 'pinch') startPinch(now, distance);
      if (now.pinch) setZoom(Math.max(furthest, Math.min(now.pinch.scale * distance / now.pinch.distance, CLOSEST)));
      return;
    }
    if (now.mode === 'pinch') {
      now.mode = 'done'; // the finger that is left does nothing
    }
    const x = xOf(event);
    if (now.mode === 'wait' && Math.abs(x - now.x) > SLOP) {
      if (now.hold) clearTimeout(now.hold);
      now.mode = 'scroll';
      now.x = x;
    }
    if (now.mode === 'scroll') {
      now.trail = [...now.trail.filter(({ at }) => at > Date.now() - 100), { x, at: Date.now() }];
      scrub(now.time - (x - now.x) / scale);
    } else if (now.mode === 'edge' && (edge.current!.by !== null || Math.abs(x - now.x) >= 3)) {
      dragEdge(x);
      pushEdge(x);
    } else if (now.mode === 'move') {
      carry(x);
    }
  };

  const release = (event: GestureResponderEvent) => {
    const now = touch.current;
    touch.current = null;
    if (!now) return;
    if (now.hold) clearTimeout(now.hold);
    const tap = now.mode === 'wait' || (now.mode === 'edge' && edge.current!.by === null);
    if (now.mode === 'edge') dropEdge(false);
    if (now.mode === 'move') drop(false);
    if (now.mode === 'scroll') {
      const [first] = now.trail.filter(({ at }) => at > Date.now() - 100);
      const passed = first ? Date.now() - first.at : 0;
      if (passed > 10) startFling((first.x - xOf(event)) / passed / scale);
    }
    if (tap) {
      const pos = cuts.pos(timeAt(now.x));
      if (editor.selecting && !now.onRuler) editor.pick(pos);
      else editor.go(pos);
    }
  };

  const cancel = () => {
    if (touch.current?.hold) clearTimeout(touch.current.hold);
    touch.current = null;
    if (edge.current) dropEdge(true);
    if (moving.current) drop(true);
  };

  const measure = useCallback(() => box.current?.measureInWindow((x) => { pageX.current = x ?? 0; }), []);
  useEffect(measure, [width]);

  const [step, parts] = rulerStep(scale * 1000);
  const marks = [];
  if (!moving.current) {
    const gap = step * 1000 / parts;
    const last = Math.min(Math.floor(cuts.total() / gap), Math.ceil(to / scale / gap));
    for (let i = Math.max(0, Math.floor(from / scale / gap)); i <= last; i++) {
      const x = i * gap * scale;
      marks.push(i % parts === 0
        ? <Text key={i} style={[styles.label, { left: x - 40, color: theme.ruler }]}>{label(i / parts * step)}</Text>
        : <View key={i} style={[styles.dot, { left: x - 1.5, backgroundColor: theme.dim }]} />);
    }
  }

  return (
    <View
      ref={box}
      style={{ height, overflow: 'hidden' }}
      onLayout={measure}
      accessibilityLabel="Timeline"
      testID="timeline"
      onStartShouldSetResponder={() => true}
      onMoveShouldSetResponder={() => true}
      onResponderTerminationRequest={() => false}
      onResponderGrant={press}
      onResponderMove={slide}
      onResponderRelease={release}
      onResponderTerminate={cancel}
    >
      <View pointerEvents="none" style={StyleSheet.absoluteFill}>
        {moving.current
          ? <Squares editor={editor} cuts={cuts} moving={moving.current} sizes={sizes} height={height} aspect={aspect} />
          : (
            <Animated.View style={{ transform: [{ translateX: shift }] }}>
              {marks}
              {spans.map(({ start, end, clip }) => (end * scale < from || start * scale > to ? null : (
                <ClipView key={`${clip.ranges[0][0]} ${clip.keep}`} {...{ editor, clip, scale, from, to, sizes, waves, theme, pictureWidth }}
                  left={start * scale} highlighted={highlighted.has(clip)} />
              )))}
              {edge.current && (
                <Playhead x={cuts.time(editor.pos) * scale} top={sizes.ruler} height={height} theme={theme} />
              )}
            </Animated.View>
          )}
        {!moving.current && !edge.current && <Playhead x={middle} top={sizes.ruler} height={height} theme={theme} />}
      </View>
    </View>
  );
}

/** Where the dragged clip is now: restored video before it can have gone into it. */
function edgeIndex(cuts: Cuts, drag: EdgeDrag) {
  return cuts.index(drag.pos);
}

/** How far this side has to move to end up at the playhead, or null if it can't. */
function distanceToPlayhead(cuts: Cuts, pos: number, index: number, right: boolean, scale: number) {
  const clip = cuts.clips[index];
  let distance: number;
  if (cuts.at(pos) === clip) {
    distance = cuts.offset(pos) - (right ? lengthOf(clip) : 0);
  } else {
    distance = pos - (right ? clip.ranges[clip.ranges.length - 1][1] : clip.ranges[0][0]);
    const before = cuts.clips;
    cuts.clips = [...before]; // only to try it
    const reached = cuts.moveEdge(index, right, distance) === pos;
    cuts.clips = before;
    if (!reached) return null;
  }
  return Math.abs(distance) * scale >= 1 ? distance : 0;
}

type Part = { start: number; end: number; left: number; right: number };

/** The ranges of a clip with where they are on the timeline. */
function partsOf(clip: Clip, left: number, scale: number): Part[] {
  return clip.ranges.map(([start, end]) => {
    const part = { start, end, left, right: left + (end - start) * scale };
    left = part.right;
    return part;
  });
}

/**
 * The pictures that cover this part of the video, as far as they are between from and to. They keep their place
 * in the video, so moving a clip loads nothing new.
 */
function slots(part: Part, scale: number, width: number, from: number, to: number, duration: number) {
  const offset = part.left - part.start * scale; // where the start of the video would be
  const first = Math.floor((Math.max(part.left, from) - offset) / width);
  const last = Math.ceil((Math.min(part.right, to) - offset) / width);
  const result = [];
  for (let i = first; i < last; i++) {
    result.push({ x: offset + i * width, pos: Math.max(0, Math.min(Math.floor((i + 0.5) * width / scale), duration - 1)) });
  }
  return result;
}

type ClipProps = {
  editor: Editor; clip: Clip; left: number; scale: number; from: number; to: number; highlighted: boolean;
  sizes: Sizes; waves: boolean; theme: Theme; pictureWidth: number;
};

const ClipView = memo(function ClipView(props: ClipProps) {
  const { editor, clip, scale, from, to, highlighted, sizes, waves, theme, pictureWidth } = props;
  useSignal(editor.thumbnails.loaded);
  const right = props.left + lengthOf(clip) * scale;
  // The part outside the screen is cut off, because views can't be as wide as an hour of video.
  const left = Math.max(props.left, from);
  const width = Math.max(1, Math.min(right, to) - left - 2);
  const height = sizes.track + (waves ? sizes.wave : 0);
  const parts = partsOf(clip, props.left, scale).filter((part) => part.right > from && part.left < to);
  const edgeColor = highlighted ? theme.accent : clip.keep ? theme.clip : theme.removedEdge;
  const handles = clip.keep && highlighted && right - props.left > 3 * HANDLE;
  return (
    <View style={[styles.clip, { left: left + 1, width, top: sizes.ruler, height, backgroundColor: clip.keep ? theme.clip : theme.removed }]}>
      {parts.map((part) => {
        const start = Math.max(part.left, from);
        return (
          <View key={part.start} style={{ position: 'absolute', left: start - left - 1, top: 0, height: sizes.track, width: Math.min(part.right, to) - start, overflow: 'hidden' }}>
            {slots(part, scale, pictureWidth, from, to, editor.cuts?.duration ?? part.end).map(({ x, pos }) => {
              const uri = editor.thumbnails.nearest(pos);
              return uri && (
                <Image key={x} source={{ uri }} fadeDuration={0} resizeMode="cover"
                  style={{ position: 'absolute', left: x - start, width: pictureWidth + 0.5, height: sizes.track }} />
              );
            })}
          </View>
        );
      })}
      {waves && (
        <View style={{ position: 'absolute', left: 0, right: 0, top: sizes.track, height: sizes.wave, backgroundColor: theme.waveBack }}>
          <Wave {...{ editor, scale, width, theme }} parts={parts} left={left + 1} height={sizes.wave} />
        </View>
      )}
      {!clip.keep && (
        <View style={[StyleSheet.absoluteFill, styles.center, { backgroundColor: theme.removedCover }]}>
          {width > 64 && <Text style={{ color: theme.removedText, fontSize: 12 }}>removed</Text>}
        </View>
      )}
      <View style={[StyleSheet.absoluteFill, { borderWidth: 2, borderColor: edgeColor, borderRadius: 5 }]} />
      {handles && ([['left', props.left >= from], ['right', right <= to]] as const).map(([side, shown]) => shown && (
        <View key={side} style={[styles.handle, styles.center, { [side]: 0, backgroundColor: theme.accent }]}>
          <View style={styles.grip} />
        </View>
      ))}
    </View>
  );
});

type WaveProps = { editor: Editor; parts: Part[]; left: number; width: number; height: number; scale: number; theme: Theme };

/** How loud the clip is, one line per few pixels. */
function Wave({ editor, parts, left, width, height, scale, theme }: WaveProps) {
  useSignal(editor.waveform.loaded);
  const middle = height / 2;
  let path = '';
  for (const part of parts) {
    const end = Math.min(part.right, left + width);
    for (let x = Math.ceil(Math.max(part.left, left) / BAR) * BAR; x < end; x += BAR) {
      const pos = part.start + (x - part.left) / scale;
      const loud = editor.waveform.loudest(pos, Math.min(pos + BAR / scale, part.end)) / 255 * (middle - 3);
      const reach = Math.max(loud, 0.5);
      path += `M${(x - left + 1).toFixed(1)} ${(middle - reach).toFixed(1)}V${(middle + reach).toFixed(1)}`;
    }
  }
  return <Svg width={width} height={height}><Path d={path} stroke={theme.wave} strokeWidth={BAR - 1} /></Svg>;
}

function Playhead({ x, top, height, theme }: { x: number; top: number; height: number; theme: Theme }) {
  return (
    <>
      <View style={{ position: 'absolute', left: x - 2, width: 4, top, height: height - top, backgroundColor: theme.playheadEdge }} />
      <Svg width={12} height={12} style={{ position: 'absolute', left: x - 6, top: top - 12 }}>
        <Path d="M0 0H12V7L6 12L0 7Z" fill={theme.playhead} />
      </Svg>
      <View style={{ position: 'absolute', left: x - 1, width: 2, top: top - 3, height: height - top + 3, backgroundColor: theme.playhead }} />
    </>
  );
}

type SquaresProps = { editor: Editor; cuts: Cuts; moving: Moving; sizes: Sizes; height: number; aspect: number };

/** While a clip is carried around, all of them are small squares. */
function Squares({ editor, cuts, moving, sizes, height, aspect }: SquaresProps) {
  const theme = useTheme();
  const clips = useMemo(() => cuts.visible(), [cuts, cuts.clips]);
  const order = clips.filter((clip) => clip !== moving.clip);
  order.splice(moving.to, 0, moving.clip);
  const top = sizes.ruler + (height - sizes.ruler - sizes.track) / 2;
  return clips.map((clip) => {
    const carried = clip === moving.clip;
    const longest = clip.ranges.reduce((a, b) => (b[1] - b[0] > a[1] - a[0] ? b : a));
    const uri = editor.thumbnails.nearest((longest[0] + longest[1]) / 2);
    const left = carried ? moving.x - moving.pitch / 2 : moving.row + order.indexOf(clip) * moving.pitch;
    return (
      <Square key={clip.ranges[0][0]} left={left} still={!carried}
        style={{ top: top - (carried ? 10 : 0), width: moving.pitch - 6, height: sizes.track, zIndex: carried ? 1 : 0,
          borderColor: carried ? theme.accent : clip.keep ? theme.clip : theme.removedEdge }}>
        {uri && <Image source={{ uri }} fadeDuration={0} resizeMode="cover" style={{ width: Math.max(sizes.track * aspect, moving.pitch), height: sizes.track }} />}
        {!clip.keep && <View style={[StyleSheet.absoluteFill, { backgroundColor: theme.removedCover }]} />}
      </Square>
    );
  });
}

function Square({ left, still, style, children }: { left: number; still: boolean; style: object; children: React.ReactNode }) {
  const [place] = useState(() => new Animated.Value(left));
  useEffect(() => {
    if (still) Animated.timing(place, { toValue: left, duration: 120, useNativeDriver: false }).start();
    else place.setValue(left);
  }, [left, still]);
  return (
    <Animated.View style={[styles.square, styles.center, style, { transform: [{ translateX: place }] }]}>
      {children}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  center: { alignItems: 'center', justifyContent: 'center' },
  label: { position: 'absolute', top: 1, width: 80, textAlign: 'center', fontSize: 11, fontVariant: ['tabular-nums'] },
  dot: { position: 'absolute', top: 7, width: 3, height: 3, borderRadius: 1.5 },
  clip: { position: 'absolute', overflow: 'hidden', borderRadius: 5 },
  handle: { position: 'absolute', top: 0, bottom: 0, width: HANDLE },
  grip: { width: 2, height: 18, borderRadius: 1, backgroundColor: '#1e1e1e' },
  square: { position: 'absolute', left: 3, overflow: 'hidden', borderWidth: 2, borderRadius: 6, backgroundColor: '#101014' },
});
