import React, {useId} from 'react';
import {
  AbsoluteFill, Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig,
} from 'remotion';

const neutralGrade = {brightness: 1, contrast: 1, saturation: 1, temperature: 0, vignette: 0};
const easing = {linear: Easing.linear, sine: Easing.inOut(Easing.sin)};
const lerp = (from, to, progress) => from + (to - from) * progress;

function CameraImage({scene, progress, grade}) {
  const filterId = useId();
  const from = scene.camera?.from ?? [1, 0, 0];
  const to = scene.camera?.to ?? from;
  const [scale, x, y] = from.map((value, index) => lerp(value, to[index], progress));
  const zoom = Math.max(1, scale);
  const travel = (zoom - 1) * 50;
  const clamp = (percent) => Math.max(-travel, Math.min(travel, percent));

  // Малий зсув червоного та синього каналів без зміни нейтральної геометрії кадру.
  const warm = 1 + grade.temperature * 0.12;
  const cool = 1 - grade.temperature * 0.12;
  return <>
    <svg width={0} height={0} aria-hidden="true" style={{position: 'absolute'}}>
      <defs>
        <filter id={filterId} colorInterpolationFilters="sRGB">
          <feColorMatrix type="matrix" values={`${warm} 0 0 0 0  0 1 0 0 0  0 0 ${cool} 0 0  0 0 0 1 0`} />
        </filter>
      </defs>
    </svg>
    <AbsoluteFill style={{
      filter: `url("#${filterId}") brightness(${grade.brightness}) contrast(${grade.contrast}) saturate(${grade.saturation})`,
    }}>
      <Img src={staticFile(scene.source)} style={{
        width: '100%', height: '100%', objectFit: 'cover',
        transform: `translate(${clamp(x)}%, ${clamp(y)}%) scale(${zoom})`,
      }} />
    </AbsoluteFill>
  </>;
}

function CinematicCaption({captions, center}) {
  const frame = useCurrentFrame();
  const {fps, height, width} = useVideoConfig();
  const time = frame * 1000 / fps;
  const cue = captions.find(({start_ms, end_ms}) => start_ms <= time && time < end_ms);
  if (!cue) return null;
  return <div style={{
    position: 'absolute', bottom: '4.5%', left: `${center}%`, translate: '-50% 0',
    width: `${Math.min(84, 2 * (Math.min(center, 100 - center) - 5))}%`,
    fontFamily: '"Segoe UI", Arial, sans-serif', fontSize: 38 * Math.min(height, width) / 1080,
    fontWeight: 600, color: '#fcfaf2', textAlign: 'center', lineHeight: 1.16,
    whiteSpace: 'pre-line', overflowWrap: 'anywhere', textShadow: '0 2px 3px #000, 0 2px 13px #000',
  }}>{cue.text}</div>;
}

export function CinematicStill({scene}) {
  const frame = useCurrentFrame();
  const settings = scene.cinematic;
  const lastFrame = scene.frames - 1;
  const progress = interpolate(frame, [0, Math.max(1, lastFrame)], [0, 1], {
    easing: easing[settings.interpolation ?? 'sine'], extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
  });
  const from = {...neutralGrade, ...settings.grade?.from};
  const to = {...from, ...settings.grade?.to};
  const grade = Object.fromEntries(Object.keys(neutralGrade).map((key) => [key, lerp(from[key], to[key], progress)]));
  const fade = (distance, frames) => frames > 0 ? easing.sine(Math.max(0, 1 - distance / frames)) : 0;
  const darkness = Math.max(fade(frame, settings.fade_in_frames), fade(lastFrame - frame, settings.fade_out_frames));

  return <AbsoluteFill style={{overflow: 'hidden', background: '#000'}}>
    <CameraImage scene={scene} progress={progress} grade={grade} />
    <AbsoluteFill style={{
      background: 'radial-gradient(ellipse at 50% 46%, transparent 43%, #000 100%)', opacity: grade.vignette,
    }} />
    <CinematicCaption captions={scene.captions ?? []} center={settings.caption_center ?? 50} />
    <AbsoluteFill style={{background: '#000', opacity: darkness}} />
  </AbsoluteFill>;
}
